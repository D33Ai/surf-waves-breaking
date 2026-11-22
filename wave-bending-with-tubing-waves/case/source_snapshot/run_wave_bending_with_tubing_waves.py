#!/usr/bin/env python3
"""Supervise one isolated wave_bending_with_tubing_waves Beach R1 GPU run and its completion-only export.

Run this supervisor detached from a terminal. It never signals an unrelated job.
The optional postprocess command file is JSON: ["python", "export.py", ...]
or {"argv": [...]}. No shell expansion is performed.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import re
from pathlib import Path
import shutil
import signal
import subprocess
import time
import traceback
import uuid
import xml.etree.ElementTree as ET

GIB = 1024**3
STOP_SIGNAL = None


def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def atomic_json(path, value):
    path = Path(path)
    tmp = path.with_name('.' + path.name + '.' + str(os.getpid()) + '.tmp')
    with tmp.open('w', encoding='utf-8') as handle:
        json.dump(value, handle, indent=2, allow_nan=False)
        handle.write('\n')
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def available_ram():
    values = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
    return int(values['MemAvailable'].split()[0]) * 1024


def existing_ancestor(path):
    path = Path(path)
    while not path.exists():
        if path.parent == path:
            raise FileNotFoundError(str(path))
        path = path.parent
    return path


def disk_state(run):
    # WSL ext4 can advertise more space than the Windows disk backing its VHDX.
    linux_free = shutil.disk_usage(existing_ancestor(run)).free
    host = Path('/mnt/c')
    windows_free = shutil.disk_usage(host).free if host.is_dir() else None
    actual_free = min(linux_free, windows_free) if windows_free is not None else linux_free
    return dict(linux_free_bytes=linux_free, windows_c_free_bytes=windows_free,
                actual_free_bytes=actual_free)


def number(value, kind=float):
    parsed = kind(str(value).replace(',', '').strip())
    if not math.isfinite(parsed):
        raise ValueError('Nonfinite numeric value')
    return parsed


def read_progress(run):
    path = run / 'RunPARTs.csv'
    if not path.is_file():
        return {}
    content = path.read_text(errors='replace')
    lines = content.splitlines()
    if not lines:
        return {}
    # A concurrently written, incomplete trailing row must not become progress.
    if content and not content.endswith(('\n', '\r')):
        lines = lines[:-1]
    if not lines:
        return {}
    lines[0] = lines[0].lstrip('#')
    rows = []
    for row in csv.DictReader(io.StringIO('\n'.join(lines)), delimiter=';'):
        try:
            part = number(row.get('Part', ''), int)
            physical = number(row['TimeStep [s]'])
            excluded = number(row['NpOut'], int)
            saved = number(row['NpSave'], int)
            steps = number(row['Steps'], int)
            if part < 0 or physical < 0 or excluded < 0 or saved < 1 or steps < 0:
                continue
            rows.append((part, physical, excluded, steps, row))
        except (KeyError, TypeError, ValueError):
            continue
    if not rows:
        return {}
    # One row per native part; avoid counting a duplicated CSV record twice.
    rows = sorted({row[0]: row for row in rows}.values())
    part, physical, _, _, native = rows[-1]
    result = dict(simulation_time_s=physical, saved_time_s=physical,
                  saved_part=part, frames_saved=len(rows),
                  cumulative_particles_out=sum(row[2] for row in rows),
                  cumulative_steps=sum(row[3] for row in rows), last_native_row=native)
    if len(rows) >= 2:
        previous = rows[-2]
        result['last_saved_interval_s'] = physical - previous[1]
        result['last_frame_runtime_s'] = number(native.get('PartRuntime [s]', 0))
    for source, destination in [('NpfSim', 'water_particles'), ('NpbSim', 'boundary_particles'),
                                ('NpSim', 'particles_simulated')]:
        try:
            result[destination] = number(native[source], int)
        except (KeyError, TypeError, ValueError):
            pass
    return result


def gpu_state(previous=None):
    result = dict(previous or {})
    exe = shutil.which('nvidia-smi') or '/usr/lib/wsl/lib/nvidia-smi'
    fields = 'name,utilization.gpu,memory.used,memory.total,temperature.gpu'
    try:
        completed = subprocess.run([exe, '-i', '0', '--query-gpu=' + fields,
                                    '--format=csv,noheader,nounits'], capture_output=True,
                                   text=True, timeout=4, check=False)
        if completed.returncode:
            raise RuntimeError(completed.stderr.strip()[:500] or 'nvidia-smi failed')
        values = next(csv.reader(completed.stdout.splitlines()))
        result = dict(name=values[0].strip(), utilization_percent=number(values[1]),
                      memory_used_mib=number(values[2]), memory_total_mib=number(values[3]),
                      temp_c=number(values[4]), sampled_utc=stamp(), stale=False)
    except (OSError, subprocess.TimeoutExpired, RuntimeError, ValueError, IndexError, StopIteration) as error:
        result.update(stale=True, sample_error=str(error), last_attempt_utc=stamp())
    return result


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def load_postprocess(path):
    if path is None:
        return None
    value = json.loads(path.read_text(encoding='utf-8-sig'))
    argv = value.get('argv') if isinstance(value, dict) else value
    if not isinstance(argv, list) or not argv or not all(isinstance(v, str) and v and '\0' not in v for v in argv):
        raise ValueError('Postprocess command JSON must contain a nonempty string argv array')
    return argv


def same_process(proc, expected_command):
    if proc.poll() is not None:
        return False
    try:
        actual = Path(f'/proc/{proc.pid}/cmdline').read_bytes().split(b'\0')
    except (FileNotFoundError, PermissionError):
        return False
    expected = [os.fsencode(value) for value in expected_command]
    return actual[:len(expected)] == expected


def terminate_owned(proc, command):
    if proc.poll() is not None:
        return proc.returncode
    if not same_process(proc, command):
        raise RuntimeError('Child process identity changed; no signal was sent')
    proc.terminate()
    try:
        return proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        if not same_process(proc, command):
            raise RuntimeError('Child process identity changed; no kill signal was sent')
        proc.kill()
        return proc.wait(timeout=10)


def requested_signal(signum, _frame):
    global STOP_SIGNAL
    STOP_SIGNAL = signum


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', type=Path, required=True, help='Generated native case path without extension')
    parser.add_argument('--run', type=Path, required=True, help='New directory; existing directories are never reused')
    parser.add_argument('--end', type=float, default=13.)
    parser.add_argument('--tout', type=float, default=.05)
    parser.add_argument('--bin', type=Path, required=True, help='Binary directory, or the GPU solver executable')
    parser.add_argument('--cache-dir', type=Path, required=True)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--viewer', type=Path, required=True, help='Viewer directory receiving live status and progress')
    parser.add_argument('--stage', choices=['pilot', 'production'], required=True)
    parser.add_argument('--postprocess-command', type=Path, help='JSON argv array to execute after verified completion')
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.end <= 0 or args.tout <= 0 or not math.isfinite(args.end + args.tout):
        raise ValueError('Physical duration and output interval must be finite and positive')
    run, project, viewer = args.run.resolve(), args.project.resolve(), args.viewer.resolve()
    if run.exists():
        raise FileExistsError('Existing run preserved: ' + str(run))
    if not project.is_dir():
        raise FileNotFoundError('Project directory must already exist: ' + str(project))
    run.mkdir(parents=True, exist_ok=False)
    viewer.mkdir(parents=True, exist_ok=True)
    wall_start, monotonic_start = time.time(), time.monotonic()
    state = dict(run_id=uuid.uuid4().hex, name='wave_bending_with_tubing_waves Beach R1', stage=args.stage,
                 status='starting', solver_status='starting', solver_complete=False,
                 started_utc=stamp(), updated_utc=stamp(), started_epoch_s=wall_start,
                 end_time_s=args.end, target_s=args.end, simulation_time_s=0.,
                 saved_time_s=0., frames_saved=0, elapsed_s=0., eta_s=None,
                 last_progress_age_s=None, cumulative_particles_out=0,
                 solver_pid=None, runner_pid=os.getpid(), solver_running=False,
                 cpu_threads=2, run=str(run), project=str(project), viewer=str(viewer),
                 gpu=dict(name=None, utilization_percent=None, memory_used_mib=None,
                          memory_total_mib=None, temp_c=None, stale=True),
                 postprocess_status='not_started', physical_validation=False)
    child, child_command = None, None
    last_gpu_sample = -1e30
    last_physical = 0.
    last_progress_wall = wall_start

    def save():
        state['updated_utc'] = stamp()
        state['elapsed_s'] = max(0., time.time() - wall_start)
        state['monotonic_elapsed_s'] = time.monotonic() - monotonic_start
        state['wall_seconds'] = state['elapsed_s']
        for directory in dict.fromkeys((run, project, viewer)):
            atomic_json(directory / 'status.json', state)
            atomic_json(directory / 'progress.json', state)

    def refresh(include_native=True):
        nonlocal last_gpu_sample, last_physical, last_progress_wall
        if include_native:
            native = read_progress(run)
            state.update(native)
            physical = state['simulation_time_s']
            if physical > last_physical:
                last_physical = physical
                last_progress_wall = time.time()
                state['last_progress_utc'] = stamp()
            state['last_progress_age_s'] = max(0., time.time() - last_progress_wall)
            if physical > 0:
                state['eta_s'] = max(0., args.end - physical) * (time.time() - wall_start) / physical
                state['eta_provisional'] = True
        if time.monotonic() - last_gpu_sample >= 30:
            state['gpu'] = gpu_state(state.get('gpu'))
            last_gpu_sample = time.monotonic()
        state['available_ram_gib'] = available_ram() / GIB
        state['disk'] = disk_state(run)
        save()

    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, requested_signal)
    try:
        save()
        case = args.case.resolve()
        if case.suffix in ('.xml', '.bi4'):
            case = case.with_suffix('')
        xml_path, bi4_path = Path(str(case) + '.xml'), Path(str(case) + '.bi4')
        if not bi4_path.is_file():
            raise FileNotFoundError('Generated native particle input missing: ' + str(bi4_path))
        particles = ET.parse(xml_path).find('execution/particles')
        if particles is None:
            raise ValueError('Generated case XML has no execution/particles count')
        particle_count = int(particles.get('np'))
        if particle_count <= 0:
            raise ValueError('Generated case has no particles')
        bin_path = args.bin.resolve()
        binary = bin_path / 'DualSPHysics5.4_linux64' if bin_path.is_dir() else bin_path
        if not binary.is_file() or not os.access(binary, os.X_OK):
            raise FileNotFoundError('Executable GPU solver missing: ' + str(binary))
        postprocess = load_postprocess(args.postprocess_command)
        native_frames_expected = int(math.ceil(args.end / args.tout - 1e-9)) + 1
        native_bytes_expected = native_frames_expected * particle_count * 44
        # Measured pilot review is 5.99GB (131 surfaces plus selected particles).
        # Area/time scaling to dp=.10 predicts about 62GB of surface assets;
        # allow 125GiB for all exports/ZIP plus 25GiB additional free space.
        required_disk = (math.ceil(native_bytes_expected + 150 * GIB)
                         if args.stage == 'production' else 40 * GIB)
        disks = disk_state(run)
        ram = available_ram()
        state.update(case=str(case), binary=str(binary), solver_sha256=sha256(binary),
                     particles_initial=particle_count, frames_expected=native_frames_expected,
                     native_bytes_expected=native_bytes_expected,
                     disk_required_bytes=required_disk, initial_disk=disks,
                     initial_available_ram_gib=ram / GIB, output_interval_s=args.tout,
                     postprocess_command=postprocess)
        save()
        if ram < 4 * GIB:
            raise RuntimeError('Preflight: less than 4 GiB RAM available; no solver launched')
        if disks['actual_free_bytes'] < required_disk:
            raise RuntimeError(f'Preflight: requires {required_disk / GIB:.1f} GiB actual free disk; '
                               f'only {disks["actual_free_bytes"] / GIB:.1f} GiB available; no solver launched')
        # Conservative allowance calibrated against the same installed native GPU binary.
        estimated_gpu = particle_count * 280 + 256 * 1024**2
        required_ram = max(4 * GIB, particle_count * 150 + 2 * GIB)
        current_gpu = gpu_state()
        state.update(gpu=current_gpu, estimated_gpu_bytes=estimated_gpu, required_ram_bytes=required_ram)
        save()
        if current_gpu.get('stale') or 'memory_total_mib' not in current_gpu:
            raise RuntimeError('Preflight: fresh GPU memory information is unavailable')
        free_gpu = (current_gpu['memory_total_mib'] - current_gpu['memory_used_mib']) * 1024**2
        if estimated_gpu > 10.5 * GIB or free_gpu < estimated_gpu + .5 * GIB:
            raise RuntimeError('Preflight: insufficient GPU headroom for this particle count')
        if available_ram() < required_ram:
            raise RuntimeError('Preflight: insufficient available RAM for this particle count')
        cache = args.cache_dir.resolve()
        cache.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env.update(OMP_NUM_THREADS='2', OPENBLAS_NUM_THREADS='1', CUDA_CACHE_PATH=str(cache),
                   CUDA_CACHE_MAXSIZE='1073741824',
                   LD_LIBRARY_PATH=str(binary.parent) + ':' + env.get('LD_LIBRARY_PATH', ''))
        command = [str(binary), str(case), str(run), '-gpu:0', '-ompthreads:2',
                   '-sv:binx,info', '-svres:1', f'-tmax:{args.end}', f'-tout:{args.tout}']
        state.update(command=command, cache_dir=str(cache), preflight_passed=True)
        refresh()
        if STOP_SIGNAL is not None or (run / 'STOP_REQUESTED').exists():
            state.update(status='stopped', solver_status='not_started', stop_reason='Stop requested before launch')
            save()
            return 2
        with (run / 'console.log').open('w', encoding='utf-8') as console:
            child = subprocess.Popen(command, cwd=case.parent, stdout=console, stderr=subprocess.STDOUT,
                                     env=env, start_new_session=True)
            child_command = command
            state.update(solver_pid=child.pid, solver_running=True, solver_status='initializing')
            refresh()
            while child.poll() is None:
                if STOP_SIGNAL is not None or (run / 'STOP_REQUESTED').exists():
                    reason = ('STOP_REQUESTED file in this run directory' if STOP_SIGNAL is None
                              else f'Supervisor received signal {STOP_SIGNAL}')
                    state.update(status='stopping', stop_reason=reason)
                    save()
                    terminate_owned(child, command)
                    state.update(status='stopped', solver_status='stopped')
                    break
                # A nearly full backing drive warrants a scoped safety stop; elapsed time never does.
                if disk_state(run)['actual_free_bytes'] < 5 * GIB:
                    state.update(status='stopping', stop_reason='Less than 5 GiB actual disk remains')
                    save()
                    terminate_owned(child, command)
                    state.update(status='stopped_low_disk', solver_status='stopped')
                    break
                native_log = run / 'Run.out'
                if native_log.is_file():
                    with native_log.open('rb') as handle:
                        handle.seek(max(0, native_log.stat().st_size - 65536))
                        recent_log = handle.read().decode(errors='replace')
                    adjusted = [int(x) for x in re.findall(r'WARNING:\s*([0-9]+) DTs adjusted to DtMin', recent_log)]
                    if adjusted and max(adjusted) >= 1000:
                        state.update(status='stopping', stop_reason='Repeated native minimum-step clamping requires numerical review')
                        save()
                        terminate_owned(child, command)
                        state.update(status='stopped_numerical_review', solver_status='stopped')
                        break
                refresh()
                if state['simulation_time_s'] > 0:
                    threshold = max(300., 6 * state.get('last_frame_runtime_s', 0.))
                    state['status'] = ('no_recent_saved_progress'
                                       if state['last_progress_age_s'] > threshold else 'running')
                    state['solver_status'] = state['status']
                else:
                    state['status'] = 'starting'
                save()
                time.sleep(5)
            returncode = child.wait()
        state.update(returncode=returncode, solver_running=False, solver_ended_utc=stamp())
        refresh()
        log = (run / 'Run.out').read_text(errors='replace') if (run / 'Run.out').is_file() else ''
        final_part = run / 'data' / f'Part_{state.get("saved_part", 0):04d}.bi4'
        checks = dict(returncode_zero=returncode == 0,
                      native_finished_marker='[Simulation finished' in log and 'Finished execution (code=0).' in log,
                      final_time_reached=state['simulation_time_s'] >= args.end - 1e-4,
                      final_frame_present=final_part.is_file() and final_part.stat().st_size > 0)
        complete = all(checks.values()) and not state['status'].startswith('stopped')
        state.update(completion_checks=checks, solver_complete=complete)
        if not complete:
            if not state['status'].startswith('stopped'):
                state.update(status='failed', solver_status='failed_or_incomplete',
                             error='Solver completion requirements not all satisfied')
            state['ended_utc'] = stamp()
            save()
            return 2 if state['status'].startswith('stopped') else 1
        state.update(status='solver_complete', solver_status='complete', eta_s=0,
                     solver_elapsed_s=max(0., time.time() - wall_start))
        save()
        if postprocess:
            state.update(status='exporting', postprocess_status='running', postprocess_started_utc=stamp())
            save()
            with (run / 'postprocess.log').open('w', encoding='utf-8') as output:
                child = subprocess.Popen(postprocess, cwd=project, stdout=output, stderr=subprocess.STDOUT,
                                         env=env, start_new_session=True)
                child_command = postprocess
                state['postprocess_pid'] = child.pid
                while child.poll() is None:
                    if STOP_SIGNAL is not None or (run / 'STOP_REQUESTED').exists():
                        state.update(postprocess_status='stopped', status='export_stopped',
                                     stop_reason='Scoped stop requested during export; native solver completed')
                        save()
                        terminate_owned(child, postprocess)
                        break
                    refresh(include_native=False)
                    time.sleep(5)
                export_rc = child.wait()
            state.update(postprocess_returncode=export_rc, postprocess_ended_utc=stamp())
            if state['postprocess_status'] != 'stopped':
                audit_path = run / 'native_audit.json'
                audit = json.loads(audit_path.read_text()) if audit_path.is_file() else {}
                numerical_failed = audit.get('screening_pass') is False
                state.update(status=('numerical_review_required' if numerical_failed else 'review_ready') if export_rc == 0 else 'export_failed',
                             numerical_screening_pass=audit.get('screening_pass'),
                             postprocess_status='ready' if export_rc == 0 else 'failed')
            state['ended_utc'] = stamp()
            save()
            return 0 if state['status'] in ('review_ready', 'numerical_review_required') else 3
        state.update(postprocess_status='not_configured', ended_utc=stamp())
        save()
        return 0
    except Exception as error:
        if child is not None and child.poll() is None and child_command:
            try:
                terminate_owned(child, child_command)
            except Exception as stop_error:
                state['owned_child_stop_error'] = str(stop_error)
        state.update(status='export_failed' if state.get('solver_complete') else 'failed',
                     solver_running=False, error=f'{type(error).__name__}: {error}', ended_utc=stamp())
        if state.get('solver_complete'):
            state['postprocess_status'] = 'failed'
        else:
            state['solver_status'] = 'failed'
        (run / 'supervisor_error.log').write_text(traceback.format_exc(), encoding='utf-8')
        save()
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
