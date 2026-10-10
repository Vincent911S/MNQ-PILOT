'use strict';
(() => {
  const COLORS = {data:'#43ddff',technical:'#43ffd1',regime:'#b96cff',orderflow:'#ff9b45',strategy:'#d9ff4d',supervisor:'#f4f7ff',decision:'#ff4fa3',risk:'#ff655f',execution:'#687dff',research:'#dd62ff',news:'#48ff9a'};
  const CENTERS = {data:[.115,.5],technical:[.29,.172],regime:[.29,.385],orderflow:[.29,.615],strategy:[.29,.828],supervisor:[.5,.5],decision:[.71,.5],risk:[.71,.205],execution:[.71,.795],research:[.89,.172],news:[.89,.828]};
  const ROUTES = {data:['supervisor'],technical:['data','supervisor'],regime:['data','supervisor'],orderflow:['data','supervisor'],strategy:['data','supervisor'],supervisor:['decision'],decision:['supervisor'],risk:['supervisor'],execution:['supervisor'],research:['risk','supervisor'],news:['execution','supervisor']};
  const seeded = index => { const value=Math.sin(index*9283.31+17.17)*43758.5453; return value-Math.floor(value); };
  const hexRgb = value => { const integer=parseInt(value.slice(1),16); return `${integer>>16},${(integer>>8)&255},${integer&255}`; };

  function createNeuronField(canvas, options={}) {
    if (!canvas || typeof canvas.getContext!=='function') return null;
    const context=canvas.getContext('2d');
    if (!context || typeof context.arc!=='function') return null;
    const reduced=typeof window.matchMedia==='function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const state={width:0,height:0,dpr:1,raf:null,running:false,active:true,paused:reduced,disposed:false,last:0,neurons:[],edges:[],signals:[],seen:new Set(),selected:'supervisor'};
    const names=Object.keys(CENTERS);

    function build() {
      state.neurons=[]; state.edges=[];
      names.forEach((name,clusterIndex)=>{
        const center=CENTERS[name],count=name==='supervisor'?52:27,start=state.neurons.length;
        state.neurons.push({name,x:center[0],y:center[1],baseX:center[0],baseY:center[1],r:name==='supervisor'?3.4:2.5,phase:clusterIndex});
        for(let index=1;index<count;index+=1){
          const angle=seeded(clusterIndex*211+index)*Math.PI*2;
          const radius=Math.pow(seeded(clusterIndex*397+index),.62)*(name==='supervisor'?.09:.066);
          const x=center[0]+Math.cos(angle)*radius,y=center[1]+Math.sin(angle)*radius*1.28;
          state.neurons.push({name,x,y,baseX:x,baseY:y,r:.65+seeded(index*41+clusterIndex)*1.35,phase:seeded(index*79+clusterIndex)*9});
          state.edges.push([start+index,start+Math.max(0,Math.floor((index-1)/2)),name]);
        }
      });
      names.forEach(name=>ROUTES[name].forEach(target=>state.edges.push([name,target,name,true])));
    }
    function resize(){
      const box=canvas.getBoundingClientRect(),width=Math.max(1,Math.round(box.width)),height=Math.max(1,Math.round(box.height));
      const dpr=Math.min(2,Number(window.devicePixelRatio)||1);
      if(width===state.width&&height===state.height&&dpr===state.dpr)return;
      state.width=width;state.height=height;state.dpr=dpr;canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);context.setTransform(dpr,0,0,dpr,0,0);
    }
    const point=value=>({x:value.x*state.width,y:value.y*state.height});
    const centerPoint=name=>({x:CENTERS[name][0]*state.width,y:CENTERS[name][1]*state.height});
    function line(from,to,color,alpha,width){context.beginPath();context.moveTo(from.x,from.y);context.lineTo(to.x,to.y);context.strokeStyle=`rgba(${hexRgb(color)},${alpha})`;context.lineWidth=width;context.stroke();}
    function circle(x,y,r,color,alpha,glow=0){context.beginPath();context.arc(x,y,r,0,Math.PI*2);context.fillStyle=`rgba(${hexRgb(color)},${alpha})`;context.shadowColor=color;context.shadowBlur=glow;context.fill();context.shadowBlur=0;}
    function draw(now=0){
      if(state.disposed)return;resize();const t=now/1000;context.clearRect(0,0,state.width,state.height);
      const gradient=context.createRadialGradient(state.width*.5,state.height*.5,0,state.width*.5,state.height*.5,state.width*.62);
      gradient.addColorStop(0,'rgba(92,35,180,.19)');gradient.addColorStop(.48,'rgba(0,98,132,.12)');gradient.addColorStop(1,'rgba(3,7,15,0)');context.fillStyle=gradient;context.fillRect(0,0,state.width,state.height);
      state.neurons.forEach(neuron=>{const motion=state.paused?0:1;neuron.x=neuron.baseX+Math.sin(t*.32+neuron.phase)*.0022*motion;neuron.y=neuron.baseY+Math.cos(t*.27+neuron.phase)*.002*motion;});
      state.edges.forEach(edge=>edge[3]?line(centerPoint(edge[0]),centerPoint(edge[1]),COLORS[edge[2]],.2,1.15):line(point(state.neurons[edge[0]]),point(state.neurons[edge[1]]),COLORS[edge[2]],.27,.75));
      // Continuous decorative circulation is independent of recorded agent work.
      // Fixed edge selection keeps particle work bounded, even without new data.
      if(!state.paused) state.edges.forEach((edge,index)=>{
        if(!edge[3] && index%4!==0)return;
        const from=edge[3]?centerPoint(edge[0]):point(state.neurons[edge[0]]);
        const to=edge[3]?centerPoint(edge[1]):point(state.neurons[edge[1]]);
        const progress=(t*(edge[3]?.22:.38)+seeded(index+701))%1;
        const tail=Math.max(0,progress-.13),color=COLORS[edge[2]];
        const head={x:from.x+(to.x-from.x)*progress,y:from.y+(to.y-from.y)*progress};
        line({x:from.x+(to.x-from.x)*tail,y:from.y+(to.y-from.y)*tail},head,color,.5,edge[3]?1.8:1);
        circle(head.x,head.y,edge[3]?2.8:1.8,color,.8,edge[3]?12:7);
      });
      state.neurons.forEach(neuron=>{const p=point(neuron),selected=neuron.name===state.selected,shimmer=state.paused?.78:.68+Math.sin(t*1.4+neuron.phase)*.18;circle(p.x,p.y,neuron.r*(selected?1.3:1.08),COLORS[neuron.name],Math.max(.4,shimmer),selected?11:6);});
      state.signals=state.signals.filter(signal=>{const age=now-signal.started;if(age>signal.duration)return false;const progress=Math.min(1,Math.max(0,age/signal.duration)),from=centerPoint(signal.from),to=centerPoint(signal.to),x=from.x+(to.x-from.x)*progress,y=from.y+(to.y-from.y)*progress;line(from,{x,y},COLORS[signal.node],.62,2.5);circle(x,y,4.5,COLORS[signal.node],1,20);const center=centerPoint(signal.node);circle(center.x,center.y,5+Math.sin(progress*Math.PI)*13,COLORS[signal.node],.65,24);state.neurons.filter(neuron=>neuron.name===signal.node).slice(1,9).forEach((neuron,index)=>{const local=Math.max(0,1-Math.abs(progress-(index+1)/10)*6);if(local>0)circle(neuron.x*state.width,neuron.y*state.height,2.4+local*2,COLORS[signal.node],local,14);});return true;});
      state.last=now;
    }
    function frame(now){state.raf=null;if(!state.running||!state.active||state.paused||document.hidden||state.disposed)return;draw(now);state.raf=window.requestAnimationFrame(frame);}
    function sync(){const active=state.running&&state.active&&!state.paused&&!document.hidden&&!state.disposed;if(active&&state.raf===null)state.raf=window.requestAnimationFrame(frame);if(!active&&state.raf!==null){window.cancelAnimationFrame(state.raf);state.raf=null;}if(!active&&!state.disposed)draw(state.last);}
    function flash(node,mode='live',key=''){
      if(!CENTERS[node])return false;const identity=key?`${mode}:${key}:${node}`:'';if(identity&&state.seen.has(identity))return false;
      if(identity){state.seen.add(identity);if(state.seen.size>240)state.seen.delete(state.seen.values().next().value);}
      const targets=ROUTES[node].length?ROUTES[node]:['decision'],started=typeof performance!=='undefined'&&performance.now?performance.now():Date.now();
      targets.slice(0,2).forEach((target,index)=>state.signals.push({node,from:node,to:target,started:started+index*90,duration:850}));state.signals=state.signals.slice(-32);
      if(options.onActivity)options.onActivity(mode);if(state.paused)draw(started);else sync();return true;
    }
    function setPaused(paused){state.paused=Boolean(paused);sync();return state.paused;}
    function setActive(active){state.active=Boolean(active);sync();}
    function setSelected(name){if(CENTERS[name])state.selected=name;if(state.paused)draw(state.last);}
    function start(){state.running=true;sync();}
    function redrawOnResize(){if(!state.disposed)draw(state.last);}
    function destroy(){state.disposed=true;state.running=false;sync();window.removeEventListener('resize',redrawOnResize);document.removeEventListener('visibilitychange',sync);}
    build();resize();draw(0);window.addEventListener('resize',redrawOnResize);document.addEventListener('visibilitychange',sync);start();
    return {flash,setPaused,setActive,setSelected,destroy,isPaused:()=>state.paused,_state:state};
  }
  window.createNeuronField=createNeuronField;
})();
