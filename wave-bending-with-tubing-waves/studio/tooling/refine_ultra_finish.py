from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for path in [ROOT/'outputs/WB01_Cinematic_Studio/studio.js',ROOT/'work/add_ultra_finish.py']:
    s=path.read_text(encoding='utf-8')
    old='        vec3 reflected=environment(reflect(-v,n))*metalFresnel*vec3(.32,1.10,1.60)*1.35;'
    new='''        vec3 reflectedDirection=reflect(-v,n);
        float horizonSheen=exp(-pow((reflectedDirection.y-.10)/.035,2.));
        vec3 reflectedSky=environment(reflectedDirection)+vec3(.48,.64,.92)*horizonSheen*.75;
        vec3 reflected=reflectedSky*metalFresnel*vec3(.32,1.10,1.60)*1.35;'''
    assert s.count(old)==1
    path.write_text(s.replace(old,new),encoding='utf-8')
path=ROOT/'outputs/WB01_Cinematic_Studio/studio.js'
s=path.read_text(encoding='utf-8')
old='function updateFrames(){'
new='''let savedCinematicRoughness=null;
function finishControls(){const polished=$('surface-finish').value==='ultra';if(polished&&savedCinematicRoughness===null){savedCinematicRoughness=$('roughness').value;$('roughness').min='.025';$('roughness').step='.005';$('roughness').value='.025';}else if(!polished&&savedCinematicRoughness!==null){$('roughness').min='.08';$('roughness').step='.01';$('roughness').value=savedCinematicRoughness;savedCinematicRoughness=null;}$('roughness-value').textContent=polished?'0.025':Number($('roughness').value).toFixed(2);}
function updateFrames(){finishControls();'''
assert s.count(old)==1
path.write_text(s.replace(old,new),encoding='utf-8')
print('Polished blue reflections refined and finish controls aligned',flush=True)
