// SPDX-License-Identifier: GPL-3.0-only
import {chromium} from 'playwright';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
const browser=await chromium.launch({channel:'chrome',headless:true,args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox']});
try{
    const page=await browser.newPage({viewport:{width:915,height:412},isMobile:true,hasTouch:true,deviceScaleFactor:1});
    const errors=[],network=[];
    page.on('pageerror',e=>errors.push(String(e)));
    page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
    await page.goto(pathToFileURL(resolve(process.argv[2])).href);
    await page.waitForFunction(()=>document.body.dataset.ready==='true',{},{timeout:90000});
    const initial=await page.locator('#position').textContent();
    await page.keyboard.down('KeyD');
    await page.waitForTimeout(500);
    await page.keyboard.up('KeyD');
    const moved=await page.locator('#position').textContent();
    if(initial===moved)throw Error('camera failed to move');
    await page.locator('#faster').tap();
    await page.waitForFunction(()=>document.getElementById('speed').textContent==='23 m/s',{},{timeout:10000});
    const speed=await page.locator('#speed').textContent();
    if(!speed.includes('23'))throw Error('speed control failed: '+speed);
    await page.locator('summary').tap();
    const toggle=page.locator('#layers input').first();
    await toggle.uncheck();
    if(await toggle.isChecked())throw Error('layer toggle failed');
    await page.locator('summary').tap();
    await page.locator('#home').tap();
    if(network.length||errors.length)throw Error(JSON.stringify({network,errors}));
    const data=await page.evaluate(()=>({triangles:Number(document.body.dataset.triangles),layers:document.body.dataset.layers}));
    console.log(JSON.stringify({scope:'offline_mobile_map_browser_smoke',...data,offline_requests:network.length,camera_motion:true,touch_buttons:true,layer_toggle:true,real_phone_verified:false}));
}finally{await browser.close();}
