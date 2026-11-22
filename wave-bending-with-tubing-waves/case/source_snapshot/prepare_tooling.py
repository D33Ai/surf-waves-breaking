from pathlib import Path
root=Path(__file__).resolve().parent
old=root.parent/'deathpeak'
for source,target in [('run_deathpeak.py','run_wave_bending_with_tubing_waves.py'),('diagnose_deathpeak.py','diagnose_wave_bending_with_tubing_waves.py'),('export_gauge_review.py','export_gauge_review.py')]:
    text=(old/source).read_text(encoding='utf-8').replace('Deathpeak','wave_bending_with_tubing_waves Beach R1')
    if target=='run_wave_bending_with_tubing_waves.py':
        text=text.replace("default=5.6","default=13.").replace("default=.04","default=.05")
        text=text.replace('native_bytes_expected + 40 * GIB','native_bytes_expected + 100 * GIB')
        text=text.replace("else 25 * GIB)","else 40 * GIB)")
    elif target=='diagnose_wave_bending_with_tubing_waves.py':
        text=text.replace('[3.2,4.,4.8,5.2]','[6.,7.,8.,9.,10.,11.,12.,13.]')
        text=text.replace("excluded_fraction<0.1%","excluded_fraction<0.1%")
    (root/target).write_text(text,encoding='utf-8')
print('Prepared separate supervisor, native audit and gauge exporter.')
