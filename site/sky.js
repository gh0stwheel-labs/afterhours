// Draw the night harbour at a fixed resolution to preserve its pixel grid.
const canvas=document.querySelector('canvas'), ctx=canvas.getContext('2d')
let seed=317
const rand=n=>Math.floor(((seed=seed*16807%2147483647)/2147483647)*n)
function box(x,y,w,h,paint){ctx.fillStyle=paint;ctx.fillRect(Math.round(x),Math.round(y),w,h)}
function shade(y,h,...colors){
 const g=ctx.createLinearGradient(0,y,0,y+h)
 colors.forEach((c,i)=>g.addColorStop(i/(colors.length-1),c));return g
}
const W=720,H=176, mx=501,my=68
box(0,0,W,H,shade(0,141,'#0c1c2d','#16364b','#3d6973','#feac79'))
let glow=ctx.createRadialGradient(mx,my,10,mx,my,122)
glow.addColorStop(0,'#ffcc8b55');glow.addColorStop(1,'#ffc27d00');box(0,0,W,H,glow)
for(let i=0;i<240;i++){
 const x=rand(W),y=rand(104)
 box(x,y,1,1,['#ffe3b9','#b2cfc8aa','#92b2c877'][rand(3)])
 if(i%18===0){box(x-1,y,3,1,'#ffeac388');box(x,y-1,1,3,'#ffeac388')}
}
for(let j=-23;j<=23;j++){
 let dx=Math.round(Math.sqrt(23.4**2-j*j))
 box(mx-dx,my+j,dx*2,1,j<8?'#ffdc9f':'#ffd193')
}
for(let i=0;i<26;i++){
 let x=rand(W),y=75+rand(52)
 for(let k=0;k<8;k++)box(x+rand(53),y+rand(5),rand(42)+3,1, i%2?'#ffbd832f':'#27415442')
}
for(let i=0;i<3;i++)for(let x=0;x<W;x++){
 const y=114+i*8+Math.sin(x*.033+i*3)*6+Math.sin(x*.08)*2-Math.max(0,Math.abs(x-mx)-24)*.17+rand(2)
 box(x,y,1,144-y,['#49616c','#344f5b','#224051'][i])
}
function city(start,end,base,min,max,col,lit){
 for(let x=start;x<end;){
  const w=4+rand(max/2),h=min+rand(max),y=base-h
  box(x,y,w,h,col)
  if(rand(3)==0){box(x+2,y-3,w-3,3,col);box(x+3,y-8,1,6,col);box(x+3,y-8,1,1,'#ed9763')}
  for(let a=x+1;a<x+w-1;a+=3)for(let b=y+2;b<base-1;b+=4)
    if(!rand(3))box(a,b,1+rand(2),2,rand(3)?lit:'#f8b97d')
  x+=w+rand(3)
 }
}
city(150,720,142,5,12,'#213846','#64828a')
city(285,435,143,9,25,'#132f41','#47717a')
city(564,720,143,14,34,'#132d40','#65818a')
city(605,720,143,26,53,'#0e2234','#d89463')
city(320,390,144,18,37,'#0d2435','#b58869')
box(0,143,W,33,shade(143,33,'#456070','#152f45','#0c2133'))
for(let i=0;i<1080;i++){
 let x=rand(W),y=144+rand(32)
 box(x,y,1+rand(9),1,Math.abs(x-mx)<6+(y-143)*.75?'#ffbc77aa':'#0a243a88')
}
for(let i=0;i<165;i++)box(350+rand(300),144+rand(12),rand(4)+1,1,'#efa97366')
for(let x of [425,549]){
 box(x-1,107,3,38,'#142b38');box(x,105,1,2,'#ff9a64')
 for(let k=-62;k<63;k++) {
 let h=107+Math.round(24*(1-(1-Math.abs(k)/62)**2))
 box(x+k,h,1,1,'#142b38')
 if(k%5===0)box(x+k,h,1,26+107-h,'#162d40')
 }
}
box(356,133,263,3,'#0e2433')
for(let x=379;x<603;x+=8)box(x,132,2,1,'#ffd18b')
for(let x=0;x<W;x++){
 let y=177-Math.max(0,Math.abs(x-490)-85)*.28+Math.sin(x*.065)*4
 box(x,y,1,76,'#091d2d')
 if(y<175&&!rand(5)){
 let h=rand(25)+4
 for(let i=0;i<h;i++){let w=Math.floor((i+1)/5)+rand(2);box(x-w,y-h+i,w*2+1,1,'#091d2d')}
 }
}
let fog=ctx.createLinearGradient(0,0,440,0)
fog.addColorStop(0,'#0b1d2d');fog.addColorStop(.48,'#0b1d2df9');fog.addColorStop(1,'#0b1d2d00')
box(0,0,W,H,fog)
box(0,0,W,46,shade(0,46,'#0b1d2d','#0b1d2d00'))
