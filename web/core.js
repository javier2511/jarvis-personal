// Capas generadas localmente. Sólo se recalculan al cambiar el tamaño.
(() => {
  const field = document.querySelector('#field');
  const core = document.querySelector('#core');
  const tau = Math.PI * 2;
  const {sin, cos, exp, pow} = Math;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let seed = 7;
  function random() {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  }
  function surface(canvas, w, h) {
    const dpr = Math.min(2, devicePixelRatio * 1.25);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    const c = canvas.getContext('2d');
    c.scale(dpr, dpr);
    c.translate(w / 2, h / 2);
    return c;
  }
  function glow(c, x, y, r, stops) {
    const g = c.createRadialGradient(x,y,0,x,y,r);
    for (const [offset,color] of stops) g.addColorStop(offset,color);
    c.fillStyle = g;
    c.fillRect(x-r,y-r,2*r,2*r);
  }
  function waves() {
    const w = field.clientWidth, h = field.clientHeight;
    const c = surface(field, w, h);
    const radius = core.clientWidth / 2;
    seed = 29;
    c.globalCompositeOperation = 'lighter';
    for (let i=0; i<680; i++) {
      const x = (random()-.5)*w, y = (random()-.5)*h;
      const size = random()*1.6;
      c.fillStyle = 'rgba(76,191,255,' + random()*.6 + ')';
      c.fillRect(x,y,size,size);
    }
    for (let row=0; row<=54; row++) {
      const v = row/54;
      for (let x=-w/2; x<w/2; x+=4) {
        const u = x/w;
        const amp = Math.min(h*.36, w*.135);
        const y = amp*(.38*sin(16*u+3*v)+.39*sin(12*u-4*v+3)
                   +.19*sin(28*u-2*v)+.22*(v-.5))*cos(1.9*u);
        const fade = Math.max(0,Math.min(1,(Math.abs(x)-radius*.62)/(radius*.5)));
        const alpha = (.09+.35*pow(cos(v*6),6))*fade*(1-1.85*Math.abs(u));
        c.fillStyle = 'rgba(37,172,246,' + alpha + ')';
        c.fillRect(x,y,1.45,1.35);
      }
    }
  }
  function halo(c) {
    function arc(r,a,b,color,width=1) {
      c.beginPath();
      c.strokeStyle = color;
      c.lineWidth = width;
      c.arc(0,0,r,a,b);
      c.stroke();
    }
    for (const r of [154,162,188,207,225]) arc(r,0,tau,'#5cbdec44',.85);
    for (let i=0; i<180; i++) {
      const a = i*tau/180;
      const major = i%15===0;
      arc(major?218:221,a,a+.004,major?'#b0faff':'#66cefa66',major?13:5);
      if (i%3===0) arc(173,a,a+.009,'#77ddff88',2);
    }
    for(let i=0; i<4; i++) {
      const a = i*tau/4;
      arc(191,a+.12,a+.68,'#51cdff99',2);
      arc(196,a+.16,a+.38,'#77f5ff',2);
      arc(206,a+.76,a+1.13,'#45b0e9aa',1.7);
      arc(161,a+.6,a+1.1,'#89f7ffbb',2);
      const x = 207*cos(a), y = 207*sin(a);
      glow(c,x,y,13,[[0,'#6fffffbb'],[1,'#21bbff00']]);
      c.fillStyle = '#b8ffff';
      c.beginPath();
      c.arc(x,y,2.8,0,tau);
      c.fill();
    }
  }
  function sphere(c) {
    seed = 19;
    glow(c,0,0,236,[[0,'#1166d1'],[.44,'#004388'],[.61,'#048bb444'],[1,'#047dd000']]);
    glow(c,0,0,151,[[0,'#001331'],[.73,'#021933'],[.92,'#063964'],[1,'#058ed400']]);
    c.globalCompositeOperation='lighter';
    // Tres bandas de luz en una esfera. La profundidad controla su brillo.
    for (let k=0;k<3;k++) {
      c.save();
      c.rotate([-.35,1.15,2.5][k]);
      for(let j=0;j<85;j++) {
        const z = j/84;
        c.beginPath();
        for(let i=0;i<=440;i++) {
          const t = tau*i/440;
          const r = 113 + (22-13*z)*sin(3*t+2*z+k) + 6*cos(5*t-3*z)+10*sin(2*t+3*z);
          const x = r*cos(t);
          const y = r*sin(t)*(.68+.31*z)+19*sin(2*t+z*4+k)+7*sin(4*t-z);
          c.lineTo(x,y);
        }
        c.lineWidth = .65;
        c.strokeStyle = k===1 ? 'rgba(19,100,254,.145)' : 'rgba(20,220,255,.12)';
        c.stroke();
      }
      c.restore();
    }
    for(let i=0;i<16500;i++) {
      const a = random()*tau, z = random()*2-1;
      const r = (142+4*sin(5*a+z*8)+3*cos(3*a-z*5)+random()*9)*Math.sqrt(1-z*z);
      const size = random()**3*1.8+.35;
      c.fillStyle='rgba(65,210,255,'+(.1+random()*.65)+')';
      c.fillRect(r*cos(a),r*sin(a),size,size);
    }
    glow(c,0,0,114,[[0,'#57edffbb'],[.33,'#087aff70'],[1,'#0546ad00']]);
    for(let i=0;i<3600;i++) {
      const a=random()*tau;
      const r=random()**2*76;
      c.fillStyle='rgba(95,238,255,'+random()*.72+')';
      c.fillRect(r*cos(a),r*sin(a),1.4,1.4);
    }
    glow(c,0,0,65,[[0,'#ffffff'],[.16,'#bcffff'],[.55,'#15bbff88'],[1,'#005dff00']]);
  }
  const rings = document.createElement('canvas'), ball = document.createElement('canvas');
  let ctx, size, last = 0;
  function resize() {
    size = core.clientWidth;
    if (!size) return;
    ctx = surface(core,size,size);
    function layer(canvas,draw) {
      const c = surface(canvas,size,size);
      c.scale(size/500,size/500);
      draw(c);
    }
    layer(rings,halo);
    layer(ball,sphere);
    waves();
    render(0);
  }
  let phase = 0;
  function render(t) {
    if(!ctx || !size) return;
    const busy = !['idle','waiting'].includes(document.body.dataset.state);
    const level = document.body.dataset.state === 'listening' ? window.jarvisLevel || 0 : 0;
    phase += Math.min(.05,Math.max(0,t-last/1000)) * (busy ? 1.3 : .14);
    ctx.clearRect(-size/2,-size/2,size,size);
    for(const [canvas,angle,scale] of [[rings,-t*.035,1],[ball,phase,1+level*.115+sin(t*(busy?7:1.5))*(busy?.055:.018)]]) {
      ctx.save();
      ctx.rotate(angle);
      ctx.scale(scale,scale);
      ctx.drawImage(canvas,-size/2,-size/2,size,size);
      ctx.restore();
    }
  }
  function animate(t) {
    if (!reduced.matches && t-last>40 && !document.hidden) {
      render(t/1000);
      last=t;
    }
    requestAnimationFrame(animate);
  }
  new ResizeObserver(resize).observe(field);
  requestAnimationFrame(animate);
})();
