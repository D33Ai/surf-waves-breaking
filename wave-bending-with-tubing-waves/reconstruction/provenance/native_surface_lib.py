#!/usr/bin/env python3
"""Native SPH kernel-sum isosurfaces for the completed full-particle wave run.

The installed DualSPHysics IsoSurface tool uses the native BI4 water particles.
Its default kernel-sum=0.5 contour is reconstructed on a 3D node grid, preserving
the possibility of overhangs and cavities. This script does not create a
heightfield, smooth/decimate the mesh, change the solver, or regenerate a wave.
"""
import os
os.environ['OMP_NUM_THREADS'] = '2'
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['VTK_SMP_MAX_THREADS'] = '2'
import argparse
import csv
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy

CONVERSION_PIPELINE = 'native-isosurface-exact-merge-zero-v2'


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def integer(value):
    return int(str(value).replace(',', ''))


def reconstruction_inputs(case_xml):
    root = ET.parse(case_xml).getroot()
    constants = next((node for node in root.findall('.//constants') if node.find('h') is not None), None)
    if constants is None:
        raise ValueError('Generated case XML lacks native SPH constants')
    values = {node.tag: float(node.attrib['value']) for node in constants
              if node.tag in ('dp', 'h', 'massfluid', 'rhop0')}
    return dict(source_case_xml=str(case_xml), source_case_xml_sha256=hashlib.sha256(case_xml.read_bytes()).hexdigest(),
                reconstruction_inputs=dict(particle_spacing_m=values['dp'], smoothing_length_m=values['h'],
                    native_default_support_multiplier_of_2h=1., support_radius_m=2*values['h'],
                    fluid_particle_mass_kg=values['massfluid'], reference_density_kg_m3=values['rhop0'],
                    input_fields='Native BI4 particle state and generated case constants; native tool performs SPH interpolation',
                    native_iso_variable='Kcorr (kernel sum)', iso_value=.5),
                method_documentation='https://github.com/DualSPHysics/DualSPHysics/wiki/5.-Running-DualSPHysics#556-surface-representation-isosurface')


def atomic_json(path, payload):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(payload, indent=2)+'\n', encoding='utf-8')
    os.replace(temporary, path)


def release_file_cache(path):
    if hasattr(os, 'posix_fadvise'):
        try:
            with path.open('rb') as handle:
                os.posix_fadvise(handle.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        except OSError:
            pass


def atomic_array(path, values, dtype):
    array = np.ascontiguousarray(values, dtype=dtype)
    descriptor, name = tempfile.mkstemp(prefix='.'+path.name+'.', suffix='.tmp', dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, 'wb') as handle:
            content = memoryview(array).cast('B')
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if temporary.stat().st_size != array.nbytes:
            raise IOError('Incomplete mesh buffer write')
        digest = hashlib.sha256(memoryview(array).cast('B')).hexdigest()
        os.replace(temporary, path)
        release_file_cache(path)
        return dict(bytes=array.nbytes, sha256=digest)
    finally:
        if temporary.exists():
            temporary.unlink()


def load_triangles(path):
    reader = vtk.vtkPolyDataReader()
    reader.SetFileName(str(path))
    reader.ReadAllScalarsOn()
    reader.ReadAllVectorsOn()
    reader.Update()
    source = reader.GetOutput()
    if source.GetNumberOfPoints() == 0 or source.GetNumberOfPolys() == 0:
        raise ValueError('Native IsoSurface produced an empty or invalid mesh')
    triangles = vtk.vtkTriangleFilter()
    triangles.SetInputData(source)
    triangles.PassLinesOff()
    triangles.PassVertsOff()
    triangles.Update()
    clean = vtk.vtkCleanPolyData()
    clean.SetInputConnection(triangles.GetOutputPort())
    clean.SetTolerance(0.)
    clean.SetAbsoluteTolerance(0.)
    clean.ToleranceIsAbsoluteOn()
    clean.ConvertPolysToLinesOff()
    clean.ConvertLinesToPointsOff()
    clean.ConvertStripsToPolysOff()
    clean.Update()
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputConnection(clean.GetOutputPort())
    normals.ComputePointNormalsOn()
    normals.ComputeCellNormalsOff()
    normals.SplittingOff()
    normals.ConsistencyOn()
    normals.AutoOrientNormalsOn()
    normals.Update()
    mesh = vtk.vtkPolyData()
    mesh.DeepCopy(normals.GetOutput())
    return mesh


def convert_mesh(mesh, output, part):
    positions = vtk_to_numpy(mesh.GetPoints().GetData())
    normals = vtk_to_numpy(mesh.GetPointData().GetNormals())
    point_data = mesh.GetPointData()
    velocity_array = next((point_data.GetArray(index) for index in range(point_data.GetNumberOfArrays())
                           if 'vel' in (point_data.GetArrayName(index) or '').lower()
                           and point_data.GetArray(index).GetNumberOfComponents() == 3), None)
    if velocity_array is None:
        names = [point_data.GetArrayName(index) for index in range(point_data.GetNumberOfArrays())]
        raise ValueError(f'Native surface lacks interpolated velocity; arrays={names}')
    speed = np.linalg.norm(vtk_to_numpy(velocity_array), axis=1)
    offsets = vtk_to_numpy(mesh.GetPolys().GetOffsetsArray())
    indices = vtk_to_numpy(mesh.GetPolys().GetConnectivityArray())
    if not np.all(np.diff(offsets) == 3):
        raise ValueError('Surface conversion did not produce only triangles')
    if len(indices) % 3 or np.any(indices < 0) or np.any(indices >= len(positions)):
        raise ValueError('Invalid surface triangle indices')
    if not np.isfinite(positions).all() or not np.isfinite(normals).all() or not np.isfinite(speed).all():
        raise ValueError('Nonfinite surface positions or normals')
    normal_lengths = np.linalg.norm(normals, axis=1)
    if np.any(normal_lengths < .5):
        raise ValueError('Degenerate surface vertex normals')
    used = np.unique(indices)
    unreferenced = len(positions)-len(used)
    if unreferenced:
        remap = np.empty(len(positions), dtype=np.uint32)
        remap[used] = np.arange(len(used), dtype=np.uint32)
        indices = remap[indices]
        positions, normals, speed = positions[used], normals[used], speed[used]
    vertices = np.column_stack((positions, normals, speed)).astype('<f4')
    vertex_file = f'frame_{part:04d}.vertices.bin'
    index_file = f'frame_{part:04d}.indices.bin'
    vertex_meta = atomic_array(output/vertex_file, vertices, '<f4')
    index_meta = atomic_array(output/index_file, indices, '<u4')
    bounds = mesh.GetBounds()
    properties = vtk.vtkMassProperties()
    properties.SetInputData(mesh)
    properties.Update()
    edges = vtk.vtkFeatureEdges()
    edges.SetInputData(mesh)
    edges.BoundaryEdgesOn()
    edges.NonManifoldEdgesOn()
    edges.FeatureEdgesOff()
    edges.ManifoldEdgesOff()
    edges.Update()
    return dict(vertex_file=vertex_file, index_file=index_file,
                vertex_count=len(positions), index_count=len(indices), triangle_count=len(indices)//3,
                bytes_vertices=vertex_meta['bytes'], bytes_indices=index_meta['bytes'],
                vertex_sha256=vertex_meta['sha256'], index_sha256=index_meta['sha256'],
                bounds=dict(zip(('xmin', 'xmax', 'ymin', 'ymax', 'zmin', 'zmax'), bounds)),
                mesh_area_m2=properties.GetSurfaceArea(), enclosed_mesh_volume_m3=properties.GetVolume(),
                open_or_nonmanifold_edges=edges.GetOutput().GetNumberOfCells(),
                unreferenced_vertices_removed=unreferenced,
                exact_duplicate_position_count=len(positions)-len(np.unique(positions, axis=0)),
                normal_length_range=[float(normal_lengths.min()), float(normal_lengths.max())],
                speed_range_m_s=[float(speed.min()), float(speed.max())], available=True)

