// SPDX-License-Identifier: GPL-3.0-only
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

const $=id=>document.getElementById(id);
const canvas=$('viewport'), status=$('status');
let renderer, camera, scene, center, bounds, yaw=0, pitch=-Math.PI/4, speed=15;
let joystick=[0,0], vertical=0, movingPointer=null, lookingPointer=null, lastLook=null;
let viewReady=false, last=performance.now(), frameRequested=false, held=new Set();
const layers=new Map();
const LIMIT=2_000_000;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const dir=new THREE.Vector3(), right=new THREE.Vector3(), movement=new THREE.Vector3(), up=new THREE.Vector3(0,1,0);
function renderSoon(){
    if(!frameRequested){frameRequested=true;requestAnimationFrame(frame);}
}
function fail(error){
    viewReady=false;status.textContent='Viewer unavailable: '+String(error);
    console.error(error);
}
function pose(){
    camera.rotation.order='YXZ';
    camera.rotation.set(pitch,yaw,0);
}
function reset(){
    if(!center)return;
    const distance=Math.max(25,Math.min(190,bounds.getSize(new THREE.Vector3()).length()*.22));
    yaw=0;pitch=-Math.PI/4;speed=15;
    camera.position.copy(center).add(new THREE.Vector3(0,distance,distance));
    pose();renderSoon();
}
function resize(){
    if(!renderer)return;
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(w<1||h<1)return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.5));
    renderer.setSize(w,h,false);
    camera.aspect=w/h;camera.updateProjectionMatrix();renderSoon();
}
function frame(now){
    frameRequested=false;
    if(!viewReady)return;
    const dt=clamp((now-last)/1000,0,.05);
    last=now;
    let x=joystick[0]+Number(held.has('KeyD'))-Number(held.has('KeyA'));
    let z=-joystick[1]+Number(held.has('KeyW'))-Number(held.has('KeyS'));
    let y=vertical+Number(held.has('KeyE'))-Number(held.has('KeyQ'));
    camera.getWorldDirection(dir);
    right.set(1,0,0).applyQuaternion(camera.quaternion);
    movement.copy(dir).multiplyScalar(z).addScaledVector(right,x).addScaledVector(up,y);
    if(movement.lengthSq()>1)movement.normalize();
    camera.position.addScaledVector(movement,dt*speed*(held.has('ShiftLeft')?3:1));
    camera.position.x=clamp(camera.position.x,bounds.min.x-150,bounds.max.x+150);
    camera.position.z=clamp(camera.position.z,bounds.min.z-150,bounds.max.z+150);
    camera.position.y=clamp(camera.position.y,bounds.min.y-100,bounds.max.y+500);
    renderer.render(scene,camera);
    $('speed').textContent=speed.toFixed(0)+' m/s';
    $('position').textContent='Local X '+camera.position.x.toFixed(0)+' · Y '+camera.position.y.toFixed(0)+' · Z '+camera.position.z.toFixed(0);
    if(movement.lengthSq()>0||held.size||movingPointer!==null||lookingPointer!==null)renderSoon();
}
function stopInputs(){
    joystick=[0,0];vertical=0;movingPointer=null;lookingPointer=null;lastLook=null;held.clear();
    $('stick-knob').style.transform='translate(0px,0px)';
}
function updateStick(e){
    const r=$('stick').getBoundingClientRect();
    let x=(e.clientX-r.left-r.width/2)/(r.width*.38);
    let y=(e.clientY-r.top-r.height/2)/(r.height*.38);
    const n=Math.hypot(x,y);
    if(n>1){x/=n;y/=n;}
    joystick=[x,y];$('stick-knob').style.transform='translate('+x*r.width*.38+'px,'+y*r.height*.38+'px)';
    renderSoon();
}
const stick=$('stick');
stick.addEventListener('pointerdown',e=>{if(movingPointer!==null)return;movingPointer=e.pointerId;stick.setPointerCapture(e.pointerId);updateStick(e);});
stick.addEventListener('pointermove',e=>{if(e.pointerId===movingPointer)updateStick(e);});
for(const event of ['pointerup','pointercancel','lostpointercapture'])stick.addEventListener(event,e=>{
    if(e.pointerId===movingPointer){movingPointer=null;joystick=[0,0];$('stick-knob').style.transform='translate(0px,0px)';renderSoon();}
});
canvas.addEventListener('pointerdown',e=>{if(lookingPointer!==null)return;lookingPointer=e.pointerId;lastLook=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);renderSoon();});
canvas.addEventListener('pointermove',e=>{
    if(e.pointerId!==lookingPointer||!lastLook||!viewReady)return;
    yaw-=.004*(e.clientX-lastLook[0]);pitch=clamp(pitch-.004*(e.clientY-lastLook[1]),-1.553,1.553);
    lastLook=[e.clientX,e.clientY];pose();renderSoon();
});
for(const event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,e=>{if(e.pointerId===lookingPointer){lookingPointer=null;lastLook=null;}});
function hold(button,sign){
    button.addEventListener('pointerdown',e=>{button.setPointerCapture(e.pointerId);vertical=sign;renderSoon();});
    for(const event of ['pointerup','pointercancel','lostpointercapture'])button.addEventListener(event,()=>{if(vertical===sign)vertical=0;});
}
hold($('up'),1);hold($('down'),-1);
function changeSpeed(factor){speed=clamp(speed*factor,2,100);$('speed').textContent=speed.toFixed(0)+' m/s';renderSoon();}
$('slower').onclick=()=>changeSpeed(1/1.5);
$('faster').onclick=()=>changeSpeed(1.5);
$('home').onclick=reset;
window.addEventListener('keydown',e=>{if(['KeyW','KeyA','KeyS','KeyD','KeyQ','KeyE','ShiftLeft'].includes(e.code)){held.add(e.code);e.preventDefault();renderSoon();}});
window.addEventListener('keyup',e=>held.delete(e.code));
window.addEventListener('blur',stopInputs);
document.addEventListener('visibilitychange',()=>{if(document.hidden)stopInputs();});
canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();fail('WebGL context lost; reload with fewer open tabs.');});
new ResizeObserver(resize).observe(canvas);
async function addGatePreview(){
    const encoded=$('gate-data').textContent.trim();
    if(!encoded)return 0;
    if(encoded.length>1_400_000)throw Error('gate size budget');
    const binary=atob(encoded), bytes=new Uint8Array(binary.length);
    if(bytes.length>1024*1024)throw Error('gate size budget');
    for(let i=0;i<binary.length;i++)bytes[i]=binary.charCodeAt(i);
    const gltf=await new GLTFLoader().parseAsync(bytes.buffer,'');
    gltf.scene.updateMatrixWorld(true);
    const root=new THREE.Group(), seen=new Set();
    let count=0;
    const expected=new Map([['gate-facade-candidate',432],['gate-hip-roof-candidate',8]]);
    gltf.scene.traverse(mesh=>{
        if(!mesh.isMesh)return;
        if(!expected.has(mesh.name)||seen.has(mesh.name)||Array.isArray(mesh.material)||!mesh.geometry.index)throw Error('gate part identity');
        if(mesh.geometry.index.count!==expected.get(mesh.name)*3)throw Error('gate triangle count');
        seen.add(mesh.name);count+=mesh.geometry.index.count/3;
        const g=new THREE.BufferGeometry();
        g.setAttribute('position',mesh.geometry.getAttribute('position').clone());
        g.setIndex(mesh.geometry.index.clone());
        g.applyMatrix4(mesh.matrixWorld);g.computeVertexNormals();
        const material=new THREE.MeshStandardMaterial({color:mesh.material.color.clone(),roughness:.9,side:THREE.DoubleSide,flatShading:true});
        root.add(new THREE.Mesh(g,material));
    });
    if(seen.size!==expected.size)throw Error('missing gate candidate part');
    const b=new THREE.Box3().setFromObject(root);
    if(b.isEmpty()||![...b.min.toArray(),...b.max.toArray()].every(Number.isFinite)||b.getSize(new THREE.Vector3()).length()>40)throw Error('gate extent');
    if(!bounds.clone().expandByScalar(2).containsBox(b))throw Error('gate outside canonical map bounds');
    root.visible=false;scene.add(root);
    const label=document.createElement('label'),input=document.createElement('input');
    input.type='checkbox';input.id='gate-toggle';input.checked=false;
    const update=()=>{root.visible=input.checked;document.body.dataset.gateVisible=String(root.visible);renderSoon();};
    input.onchange=update;
    label.append(input,document.createTextNode(' Gate study (hypothetical; no collision)'));$('layers').append(label);
    $('gate-focus').hidden=false;
    $('gate-focus').onclick=()=>{
        input.checked=true;update();stopInputs();
        const target=b.getCenter(new THREE.Vector3());
        camera.position.copy(target).add(new THREE.Vector3(24,12,24));
        camera.lookAt(target);
        const angles=new THREE.Euler().setFromQuaternion(camera.quaternion,'YXZ');
        yaw=angles.y;pitch=angles.x;speed=5;pose();renderSoon();
    };
    document.body.dataset.gateVisible='false';
    return count;
}
async function start(){
    try{
        status.textContent='Loading offline map…';
        const encoded=$('map-data').textContent.trim();
        if(encoded.length>64*1024*1024)throw Error('map size budget');
        const binary=atob(encoded), bytes=new Uint8Array(binary.length);
        for(let i=0;i<binary.length;i++)bytes[i]=binary.charCodeAt(i);
        if(bytes.byteLength>48*1024*1024)throw Error('map size budget');
        const gltf=await new GLTFLoader().parseAsync(bytes.buffer,'');
        gltf.scene.updateMatrixWorld(true);
        const groups=new Map();
        let triangles=0;
        gltf.scene.traverse(mesh=>{
            if(!mesh.isMesh)return;
            if(Array.isArray(mesh.material)||!mesh.geometry.index)throw Error('unsupported map primitive');
            const layer=mesh.material.name.replace(/ \(provisional\)$/,'');
            if(!['road','pedestrian','buildings','walls','retaining','terrain'].includes(layer))throw Error('unknown map layer');
            const g=new THREE.BufferGeometry();
            g.setAttribute('position',mesh.geometry.getAttribute('position').clone());
            g.setIndex(mesh.geometry.index.clone());
            g.applyMatrix4(mesh.matrixWorld);
            triangles+=g.index.count/3;
            if(triangles>LIMIT)throw Error('triangle budget');
            if(!groups.has(layer))groups.set(layer,{items:[],color:mesh.material.color.clone()});
            groups.get(layer).items.push(g);
        });
        scene=new THREE.Scene();
        scene.background=new THREE.Color(0x9db6ce);
        scene.add(new THREE.HemisphereLight(0xffffff,0x646256,2));
        const sun=new THREE.DirectionalLight(0xffffff,2);
        sun.position.set(-100,200,100);scene.add(sun);
        for(const [layer,group] of groups){
            const geometry=mergeGeometries(group.items,false);
            if(!geometry)throw Error('layer merge failed');
            geometry.computeVertexNormals();
            const material=new THREE.MeshStandardMaterial({color:group.color,roughness:.9,side:THREE.DoubleSide,flatShading:true});
            const mesh=new THREE.Mesh(geometry,material);
            scene.add(mesh);layers.set(layer,mesh);
            for(const g of group.items)g.dispose();
            const label=document.createElement('label'),input=document.createElement('input');
            input.type='checkbox';input.checked=true;
            input.onchange=()=>{mesh.visible=input.checked;renderSoon();};
            label.append(input,document.createTextNode(' '+layer));$('layers').append(label);
        }
        if(!layers.has('road'))throw Error('map lacks road layer');
        const geometryRoot=new THREE.Group();
        for(const mesh of layers.values())geometryRoot.add(mesh);
        scene.add(geometryRoot);
        bounds=new THREE.Box3().setFromObject(geometryRoot);
        center=new THREE.Box3().setFromObject(layers.get('road')).getCenter(new THREE.Vector3());
        if(bounds.isEmpty()||!center.toArray().every(Number.isFinite))throw Error('invalid map bounds');
        camera=new THREE.PerspectiveCamera(65,1,.15,2500);
        renderer=new THREE.WebGLRenderer({canvas,antialias:false,powerPreference:'high-performance'});
        renderer.outputColorSpace=THREE.SRGBColorSpace;
        const gateTriangles=await addGatePreview();
        document.body.dataset.gateTriangles=String(gateTriangles);
        viewReady=true;
        resize();reset();
        status.textContent='Ready · '+triangles.toLocaleString('en-US')+' triangles · '+layers.size+' layers';
        document.body.dataset.ready='true';
        document.body.dataset.triangles=String(triangles);
        document.body.dataset.layers=[...layers.keys()].join(',');
        renderSoon();
    }catch(error){fail(error);}
}
start();
