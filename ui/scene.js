// Orthographic voxel terrain, generated locally and scaled to the physical canvas.
function landscape(canvas,variant=0) {
  const box=canvas.getBoundingClientRect(), dpr=Math.min(window.devicePixelRatio||1,2);
  if(!box.width||!box.height)return;
  canvas.width=Math.round(box.width*dpr);canvas.height=Math.round(box.height*dpr);
  const c=canvas.getContext('2d');const w=box.width,h=box.height;
  c.scale(dpr,dpr);
  const grad=c.createLinearGradient(0,0,w,h*.75);
  const colors=variant===1?['#172834','#324a57','#cf9d84']:['#102823','#28514a','#9bbd99'];
  colors.forEach((v,i)=>grad.addColorStop(i/2,v));c.fillStyle=grad;c.fillRect(0,0,w,h);
  function poly(points,color){c.beginPath();points.forEach(([x,y],i)=>i?c.lineTo(x,y):c.moveTo(x,y));c.closePath();c.fillStyle=color;c.fill();}
  const noise=(a,b)=>{const n=Math.sin(a*127.1+b*311.7+variant*71)*43758.5453;return n-Math.floor(n)};
  const skyline=(base,amp,color,freq)=>{const pts=[[0,h]];for(let x=0;x<=w+7;x+=7){let q=x/w;pts.push([x,Math.round((base-Math.sin(q*freq+1)*amp-Math.sin(q*freq*2.7)*amp*.25)*h/3)*3]);}pts.push([w,h]);poly(pts,color)};
  const sunX=w*.79,sunY=h*.24,sz=h*.12;
  let glow=c.createRadialGradient(sunX,sunY,5,sunX,sunY,h*.48);glow.addColorStop(0,'rgba(255,232,169,.29)');glow.addColorStop(1,'rgba(255,232,169,0)');c.fillStyle=glow;c.fillRect(0,0,w,h);
  c.fillStyle='#efe2af';c.fillRect(sunX-sz/2,sunY-sz/2,sz,sz);
  for(let i=0;i<18;i++){const x=noise(i,1)*w,y=noise(i,2)*h*.5;c.fillStyle='rgba(215,232,200,.13)';c.fillRect(x,y,10+noise(i,5)*48,2+noise(i,4)*2)}
  skyline(.62,.10,'#71968a',10);skyline(.72,.12,'#4e796c',15);skyline(.81,.13,'#365f54',13);
  const scale=Math.min(w/36,h/13), dx=scale,dy=scale*.46,dh=scale*.57;
  const ox=w*.727,oy=h*.55;
  const proj=(x,y,z)=>[ox+(x-y)*dx,oy+(x+y)*dy-z*dh];
  function block(x,y,z,s,tall,top,left,right){
    let a=proj(x,y,z+tall),b=proj(x+s,y,z+tall),d=proj(x,y+s,z+tall),e=proj(x+s,y+s,z+tall);
    poly([d,e,proj(x+s,y+s,z),proj(x,y+s,z)],left);
    poly([b,proj(x+s,y,z),proj(x+s,y+s,z),e],right);poly([a,b,e,d],top)
  }
  let tiles=[];
  for(let x=-8;x<9;x++)for(let y=-6;y<7;y++){
    let radius=(x*x/69+y*y/33),r=noise(x,y);
    if(radius>1.01+(r-.5)*.24)continue;
    let ridge=3.4*Math.exp(-((x-2)**2/18+(y+2)**2/5))+1.9*Math.exp(-((x+4)**2/10+(y+1)**2/12));
    let z=Math.floor(1.3+ridge+r*.65);
    let stream=Math.abs(y-Math.sin(x*.45)*1.8-1)<.8 && x> -5;
    let thick=Math.max(1,Math.floor((1-radius)*4+2+r*2));
    tiles.push({x,y,z,thick,r,stream})
  }
  tiles.sort((a,b)=>(a.x+a.y-b.x-b.y)||(a.x-b.x));
  for(let t of tiles){let {x,y,z,thick,r,stream}=t;
    const shade=(h,s,l)=>'hsl('+h+' '+s+'% '+l+'%)';
    for(let i=thick;i>=1;i--){let a=noise(x+14*i,y);block(x,y,z-i,1,1,'#667575',shade(175,10,24+a*9),shade(177,14,18+a*9))}
    if(stream){block(x,y,z-.05,1,.20,'#72bfb6','#51988c','#427c76');}
    else {block(x,y,z,1,.20,shade(91+r*28,22,44+r*12),shade(102,18,29+r*5),shade(108,20,25+r*5));}
    if(!stream && r>.72 && (y<0 || x< -3 || x>4)){
      const ht=1.4+noise(x,44+y)*1.2;
      block(x+.42,y+.42,z+.2,.19,ht*.78,'#65563f','#66513a','#473d31');
      for(let j=0;j<4;j++){let s=.96-j*.21;block(x+(1-s)/2,y+(1-s)/2,z+.55+j*ht*.26,s,ht*.31,shade(151,24,33+j*3),shade(152,30,22+j*3),shade(158,30,17+j*3));}
    }else if(!stream && r>.62){block(x+.4,y+.4,z+.2,.24,.25,'#adc08c','#7d906c','#62785b')}
    if(stream && x>6){block(x+.87,y,z-thick-1,.13,thick+1,'#9bddd0','#79c4b8','#579e99')}
  }
  let cover=c.createLinearGradient(0,0,w*.70,0);cover.addColorStop(0,'rgba(12,27,24,.97)');cover.addColorStop(.46,'rgba(13,31,26,.86)');cover.addColorStop(1,'rgba(13,31,26,0)');c.fillStyle=cover;c.fillRect(0,0,w,h);
}

