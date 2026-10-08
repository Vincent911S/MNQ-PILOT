'use strict';
// Local, display-only chart annotations. No order or strategy semantics.
((root,factory)=>{const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;root.ChartTools=api;})(typeof window!=='undefined'?window:globalThis,()=>{
  const TYPES={level:1,vertical:1,trend:2,ray:2,extended:2,arrow:2,channel:3,rectangle:2,ellipse:2,note:1,fib:2,fibext:3,measure:2,long:2,short:2,path:0,brush:0};
  const MAX_POINTS=200;
  const finite=n=>typeof n==='number'&&Number.isFinite(n);
  const point=p=>p&&finite(p.time)&&p.time>0&&finite(p.price)?{time:Math.floor(p.time),price:p.price}:null;
  const color=value=>/^#[0-9a-fA-F]{6}$/.test(value||'')?value:'#c084fc';
  function sanitizeDrawing(d){
    if(!d||typeof d.id!=='string'||d.id.length>100||!Object.hasOwn(TYPES,d.type))return null;
    const freehand=d.type==='path'||d.type==='brush',points=freehand&&Array.isArray(d.points)&&d.points.length<=MAX_POINTS?d.points.map(point):null;
    if(freehand&&(!points||points.length<2||points.some(p=>!p)))return null;
    const a=freehand?points[0]:point(d.a),b=freehand?points[points.length-1]:point(d.b),c=point(d.c),need=TYPES[d.type];
    if(!a||need>=2&&!b||need>=3&&!c)return null;
    if(d.type==='long'&&b.price>=a.price||d.type==='short'&&b.price<=a.price)return null;
    const result={id:d.id,type:d.type,a,b:need>=2||freehand?b:null,c:need>=3?c:null,color:color(d.color),width:Number.isInteger(d.width)&&d.width>=1&&d.width<=4?d.width:2,style:['solid','dash','dot'].includes(d.style)?d.style:'solid',locked:d.locked===true,hidden:d.hidden===true,text:typeof d.text==='string'?d.text.slice(0,180):'',rr:finite(d.rr)&&d.rr>=.25&&d.rr<=10?d.rr:2};
    if(freehand)result.points=points;return result;
  }
  function appendPoint(points,target){const next=point(target);if(!Array.isArray(points)||!next||points.length>=MAX_POINTS)return points;const last=points[points.length-1];return last&&last.time===next.time&&last.price===next.price?points:[...points,next];}
  function sanitizeDrawings(value){return Array.isArray(value)?value.slice(0,100).map(sanitizeDrawing).filter(Boolean):[];}
  function storageKey(contract){return `mnq-pilot.chart-tools.v2:${encodeURIComponent(contract||'unknown')}`;}
  function load(storage,contract){try{return sanitizeDrawings(JSON.parse(storage.getItem(storageKey(contract))||'[]'));}catch(_){return [];}}
  function save(storage,contract,drawings){try{storage.setItem(storageKey(contract),JSON.stringify(sanitizeDrawings(drawings)));return true;}catch(_){return false;}}
  function segmentDistance(x,y,x1,y1,x2,y2){const dx=x2-x1,dy=y2-y1,den=dx*dx+dy*dy,t=den?Math.max(0,Math.min(1,((x-x1)*dx+(y-y1)*dy)/den)):0;return Math.hypot(x-(x1+t*dx),y-(y1+t*dy));}
  function extendLine(a,b,width,height,mode){
    const dx=b.x-a.x,dy=b.y-a.y;if(!finite(dx)||!finite(dy)||dx===0&&dy===0)return null;
    if(mode==='trend')return [a,b];
    const far=Math.max(width,height)*4,t=far/Math.hypot(dx,dy),start=mode==='extended'?{x:a.x-dx*t,y:a.y-dy*t}:a,end={x:b.x+dx*t,y:b.y+dy*t};return [start,end];
  }
  function fibPrices(a,b,extension=false,c=null){const delta=b.price-a.price,ratios=extension?[0,.618,1,1.272,1.618,2,2.618]:[0,.236,.382,.5,.618,.786,1];if(extension&&!point(c))return [];return ratios.map(ratio=>({ratio,price:(extension?c.price:a.price)+delta*ratio}));}
  function riskPrices(type,a,b,rr=2){if(type==='long'&&b.price>=a.price||type==='short'&&b.price<=a.price||!finite(rr)||rr<.25||rr>10)return null;const risk=Math.abs(a.price-b.price);return {entry:a.price,stop:b.price,target:a.price+(type==='long'?1:-1)*risk*rr,risk,reward:risk*rr};}
  function moveDrawing(d,mode,target,origin,bounds){
    const item=sanitizeDrawing(d),nextPoint=point(target);if(!item||!nextPoint||!bounds||!finite(bounds.first)||!finite(bounds.last))return null;
    let next={...item};if(mode==='body'){
      const start=point(origin);if(!start)return null;const dt=nextPoint.time-start.time,dp=nextPoint.price-start.price;
      if(item.points)next.points=item.points.map(p=>({time:p.time+dt,price:p.price+dp}));
      else for(const key of ['a','b','c'])if(item[key])next[key]={time:item[key].time+dt,price:item[key].price+dp};
    }else if(['a','b','c'].includes(mode)&&item[mode]){
      if(item.points){const points=item.points.slice();points[mode==='a'?0:points.length-1]=nextPoint;next.points=points;}
      else next[mode]=nextPoint;
    }else return null;
    next=sanitizeDrawing(next);if(!next||['a','b','c'].some(key=>next[key]&&(next[key].time<bounds.first||next[key].time>bounds.last))||next.points&&next.points.some(p=>p.time<bounds.first||p.time>bounds.last))return null;return next;
  }
  function arrowHead(a,b,size=10){const dx=b.x-a.x,dy=b.y-a.y,length=Math.hypot(dx,dy);if(!finite(length)||length<1)return null;const ux=dx/length,uy=dy/length,wing=Math.min(size,length*.45);return [{x:b.x-ux*wing-uy*wing*.55,y:b.y-uy*wing+ux*wing*.55},{x:b.x-ux*wing+uy*wing*.55,y:b.y-uy*wing-ux*wing*.55}];}
  function drawingDistance(d,x,y,project,width,height){
    if(!d||d.hidden)return Infinity;const a=project(d.a),b=d.b&&project(d.b);if(!a)return Infinity;
    if(d.type==='level')return Math.abs(y-a.y);
    if(d.type==='vertical')return Math.abs(x-a.x);
    if(d.type==='note')return Math.hypot(x-a.x,y-a.y);
    if(d.points){let distance=Infinity;for(let i=1;i<d.points.length;i++){const p=project(d.points[i-1]),q=project(d.points[i]);if(p&&q&&[p.x,p.y,q.x,q.y].every(finite))distance=Math.min(distance,segmentDistance(x,y,p.x,p.y,q.x,q.y));}return distance;}
    if(!b)return Infinity;
    if(d.type==='rectangle'||d.type==='ellipse'||d.type==='measure'||d.type==='long'||d.type==='short'){
      const left=Math.min(a.x,b.x),right=Math.max(a.x,b.x),top=Math.min(a.y,b.y),bottom=Math.max(a.y,b.y);
      if(d.type==='ellipse'&&right>left&&bottom>top){const rx=(right-left)/2,ry=(bottom-top)/2,nx=(x-(left+right)/2)/rx,ny=(y-(top+bottom)/2)/ry,radius=Math.hypot(nx,ny);return radius<=1?0:(radius-1)*Math.min(rx,ry);}
      if(x>=left&&x<=right&&y>=top&&y<=bottom)return 0;
      return Math.min(segmentDistance(x,y,left,top,right,top),segmentDistance(x,y,right,top,right,bottom),segmentDistance(x,y,right,bottom,left,bottom),segmentDistance(x,y,left,bottom,left,top));
    }
    const ends=extendLine(a,b,width,height,['trend','ray','extended'].includes(d.type)?d.type:'trend');
    return ends?segmentDistance(x,y,ends[0].x,ends[0].y,ends[1].x,ends[1].y):Infinity;
  }
  function hitTest(drawings,x,y,project,width,height,tolerance=9){for(let i=drawings.length-1;i>=0;i--){const d=drawings[i],distance=drawingDistance(d,x,y,project,width,height);if(distance<=tolerance)return d.id;}return null;}
  return {TYPES,MAX_POINTS,point,appendPoint,sanitizeDrawing,sanitizeDrawings,storageKey,load,save,extendLine,arrowHead,fibPrices,riskPrices,moveDrawing,drawingDistance,hitTest};
});
