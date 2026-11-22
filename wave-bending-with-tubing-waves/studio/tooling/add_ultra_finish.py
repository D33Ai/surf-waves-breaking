from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / 'outputs/WB01_Cinematic_Studio'
backup = ROOT / 'work/studio_v4_reference'
backup.mkdir(exist_ok=True)
for name in ['studio.js', 'film.js', 'studio.css', 'index.html', 'server.py']:
    assert not (backup / name).exists(), 'Run this updater only once'
    shutil.copy2(STUDIO / name, backup / name)

def replace(text, old, new, count=1):
    assert text.count(old) == count, (old[:80], text.count(old), count)
    return text.replace(old, new)

js = (STUDIO / 'studio.js').read_text(encoding='utf-8')
js = replace(js, 'uniform bool uRipples,uWhitewash,uClean,uShadows;',
             'uniform bool uRipples,uWhitewash,uClean,uShadows,uUltra;')
ultra = '''
    if(uUltra&&uMode==0){
        // A separate artistic conductor finish; source shape and blue ramp stay intact.
        float polishedRoughness=.025;
        float am=.006+polishedRoughness*polishedRoughness;
        float am2=am*am,dm=nh*nh*(am2-1.)+1.;
        float Dm=am2/(3.14159*dm*dm),km=(polishedRoughness+1.)*(polishedRoughness+1.)/8.;
        float Gm=(ndv/(ndv*(1.-km)+km))*(ndl/(ndl*(1.-km)+km));
        vec3 conductor=clamp(tint*vec3(.65,.95,1.12)+vec3(.002,.004,.008),vec3(.008),vec3(.98));
        vec3 metalFresnel=conductor*(1.+.28*pow(1.-ndv,5.));
        vec3 reflectedDirection=reflect(-v,n);
        float horizonSheen=exp(-pow((reflectedDirection.y-.10)/.035,2.));
        vec3 reflectedSky=environment(reflectedDirection)+vec3(.48,.64,.92)*horizonSheen*1.35;
        vec3 reflected=reflectedSky*metalFresnel*vec3(.32,1.10,1.60)*1.35;
        float metalSpecular=Dm*Gm/max(.008,4.*ndv);
        vec3 glint=mix(conductor,vec3(.82,.97,1.),.16)*(2.4*metalSpecular/(1.+metalSpecular))*visibility;
        color=reflected*(.25+.75*visibility)+tint*(.15+.35*ndl*visibility)+glint;
    }
'''
js = replace(js, '    if(uWhitewash&&uMode==0){', ultra+'    if(uWhitewash&&uMode==0){')
js = replace(js, "uniform(water,'uRoughness',Number($('roughness').value));",
             "gl.uniform1i(gl.getUniformLocation(water,'uUltra'),$('surface-finish').value==='ultra');uniform(water,'uRoughness',Number($('roughness').value));")
js = replace(js, "$('roughness').disabled=$('ripples').disabled;",
             "$('roughness').disabled=$('ripples').disabled||$('surface-finish').value==='ultra';$('surface-finish').disabled=$('ripples').disabled;")
js = replace(js, "$('water-style').value=params.get('palette')==='hawaii'?'hawaii':'metallic';",
             "$('water-style').value=params.get('palette')==='hawaii'?'hawaii':'metallic';$('surface-finish').value=params.get('finish')==='ultra'?'ultra':'cinematic';")
js = replace(js, "films.revision==='barrel_v4'&&!params.has('explore')",
             "films.revision==='barrel_v4'&&(params.get('finish')!=='ultra'||films.ultra_status==='ready')&&!params.has('explore')")
js = replace(js, "let drag=null;$('water-style').addEventListener('change',()=>{dirty=true});",
             "let drag=null;$('water-style').addEventListener('change',()=>{dirty=true});$('surface-finish').addEventListener('change',()=>{if(!window.WB01Film?.active)updateFrames();dirty=true;});")
(STUDIO / 'studio.js').write_text(js, encoding='utf-8')

html = (STUDIO / 'index.html').read_text(encoding='utf-8')
html = replace(html, '<p class="film-look-note">Choose dunes or coast, either blue palette and a film angle. Explore 3D enables free orbit.</p>',
               '<label for="surface-finish">Surface finish</label><select id="surface-finish"><option value="cinematic">Cinematic sheen</option><option value="ultra">Ultra shiny metallic</option></select><p class="film-look-note">Choose surroundings, blue palette, surface finish and film angle. Explore 3D enables free orbit.</p>')
html = replace(html, 'The native speed view retains the recorded speed field.',
               'Ultra shiny metallic uses the same selected blue spectrum with a polished conductor finish, very low reflection roughness and stronger sky and sun reflections. Its whitewash keeps the existing soft blend. Surface finish affects appearance only. The native speed view retains the recorded speed field.')
(STUDIO / 'index.html').write_text(html, encoding='utf-8')

css = (STUDIO / 'studio.css').read_text(encoding='utf-8')
css = replace(css, ':not(#water-style):not(label[for="environment"])',
              ':not(#water-style):not(label[for="surface-finish"]):not(#surface-finish):not(label[for="environment"])')
(STUDIO / 'studio.css').write_text(css, encoding='utf-8')

film = (STUDIO / 'film.js').read_text(encoding='utf-8')
film = replace(film, "angle='face',environment='desert';", "angle='face',environment='desert',finish='cinematic';")
film = replace(film, "const pickMovie=(s,a,b,e=$('environment').value)=>{const clips=manifest?.environments?.[e]?.movies||(e==='coast'?manifest?.movies:null);return clips?.[s]?.[a]?.[b]||(s==='metallic'&&a==='face'?clips?.[b]:null);};",
               "const pickMovie=(s,a,b,e=$('environment').value,finishChoice=$('surface-finish').value)=>{const clips=manifest?.environments?.[e]?.movies||(e==='coast'?manifest?.movies:null);const base=clips?.[s]?.[a]?.[b]||(s==='metallic'&&a==='face'?clips?.[b]:null);return finishChoice==='ultra'?base?.ultra:base;};")
film = replace(film, 'const movie=()=>pickMovie(style,angle,side,environment);',
               'const movie=()=>pickMovie(style,angle,side,environment,finish);')
film = replace(film, "nextEnvironment=$('environment').value;", "nextEnvironment=$('environment').value,nextFinish=$('surface-finish').value;")
film = replace(film, "$('environment').value=environment;message('This film palette and angle are being prepared.');",
               "$('environment').value=environment;$('surface-finish').value=finish;message('This surface-finish film is being prepared. Explore 3D already supports it.');")
film = replace(film, "environment=nextEnvironment;video.dataset.environment=environment;",
               "environment=nextEnvironment;finish=nextFinish;video.dataset.environment=environment;video.dataset.surfaceFinish=finish;")
film = replace(film, "+(angle==='face'?'BARREL FILM':'CLOSE OBLIQUE FILM');",
               "+(finish==='ultra'?'ULTRA METALLIC / ':'')+(angle==='face'?'BARREL FILM':'CLOSE OBLIQUE FILM');")
film = replace(film, "$('film-angle').addEventListener('change',()=>{if(active)open(side,frames[index].time_s).catch(fail);});",
               "$('film-angle').addEventListener('change',()=>{if(active)open(side,frames[index].time_s).catch(fail);});$('surface-finish').addEventListener('change',()=>{if(active)open(side,frames[index].time_s).catch(fail);});")
film = replace(film, 'return{active,side,style,angle,index,', 'return{active,side,style,angle,finish,index,')
(STUDIO / 'film.js').write_text(film, encoding='utf-8')

server = (STUDIO / 'server.py').read_text(encoding='utf-8')
server = replace(server, '(?:_(?:Desert|Coast))?_4K(?:_r[234])?',
                 '(?:_(?:Desert|Coast))?(?:_Ultra)?_4K(?:_r[2345])?')
(STUDIO / 'server.py').write_text(server, encoding='utf-8')

renderer = (ROOT / 'work/render_films_v4.py').read_text(encoding='utf-8')
for old, new in [
    ('film_frames_v4', 'film_frames_ultra'), ('barrel_v4', 'ultra_v5'),
    ('film_v4_progress', 'film_ultra_progress'), ('film_v4_RGB_hashes', 'film_ultra_RGB_hashes'),
    ('film_v4_manifest_pending', 'film_ultra_manifest_pending'),
    ('WB01_Film_V4_Render_Record', 'WB01_Film_Ultra_Render_Record'),
    ('encode_v4_', 'encode_ultra_'), ('_4K_r4', '_Ultra_4K_r5'),
    ('Barrel_Pilot_', 'Ultra_Pilot_'),
]:
    assert old in renderer, old
    renderer = renderer.replace(old, new)
renderer = replace(renderer, "'uWhitewash':True,'uClean':True,", "'uWhitewash':True,'uUltra':True,'uClean':True,")
renderer = replace(renderer, '· barrel shadows · clean reflections', '· ultra shiny metallic · barrel shadows · clean reflections')
renderer = replace(renderer, "'cosmetic_normal_ripples':False}", "'cosmetic_normal_ripples':False,'surface_finish':'ultra shiny metallic','reflection_roughness':.025}")
(ROOT / 'work/render_films_ultra.py').write_text(renderer, encoding='utf-8')

verifier = (ROOT / 'work/verify_films_v4.py').read_text(encoding='utf-8')
for old,new in [('film_v4_RGB_hashes','film_ultra_RGB_hashes'),('film_v4_manifest_pending','film_ultra_manifest_pending'),('barrel_v4','ultra_v5'),('WB01_Film_V4_Render_Record','WB01_Film_Ultra_Render_Record'),('WB01_Film_V4_Verification','WB01_Film_Ultra_Verification')]:
    verifier = verifier.replace(old,new)
verifier = replace(verifier, "tmp=STUDIO/'media/manifest.tmp';tmp.write_text(json.dumps(manifest,indent=2),encoding='utf-8');tmp.replace(STUDIO/'media/manifest.json')",
'''catalog=json.loads((STUDIO/'media/manifest.json').read_text(encoding='utf-8'))
assert catalog['revision']=='barrel_v4' and catalog['status']=='ready'
for environment,env in manifest['environments'].items():
    for style,angles in env['movies'].items():
        for angle,sides in angles.items():
            for side,clip in sides.items():
                catalog['environments'][environment]['movies'][style][angle][side]['ultra']=clip
catalog['movies']=catalog['environments']['desert']['movies']
catalog.update(ultra_status='ready',ultra_revision='ultra_v5',surface_finishes={'cinematic':'Cinematic sheen','ultra':'Ultra shiny metallic'},ultra_verification=manifest['lossless_verification'])
tmp=STUDIO/'media/manifest.tmp';tmp.write_text(json.dumps(catalog,indent=2),encoding='utf-8');tmp.replace(STUDIO/'media/manifest.json')''')
(ROOT / 'work/verify_films_ultra.py').write_text(verifier, encoding='utf-8')
print('Ultra finish, controls and full-frame film tooling prepared', flush=True)
