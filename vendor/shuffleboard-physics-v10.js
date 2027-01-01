/* Shuffleboard motion model. Matter.js 0.20.0, MIT; scoring is handled by the game. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory;
  else root.ShuffleboardPhysics = factory(root.Matter);
})(typeof globalThis === 'undefined' ? this : globalThis, function (Matter) {
  'use strict';
  if (!Matter) return null;
  const {Engine, Bodies, Body, Composite, Events} = Matter;
  const SCALE = 16, DT = 1000 / 240, BASE = 1000 / 60, ACCEL = 90;
  const center = d => ({x: 4 + d.x, y: (d.s === 'shooting' ? 178 : 4) + d.y});
  const speed = b => Math.hypot(Body.getVelocity(b).x, Body.getVelocity(b).y);
  const off = p => p.x < 4 || p.x > 76 || p.y < 4 || p.y > 196;
  // Lateral surface bias acts only on moving discs; static discs remain stationary.
  const brake = (b, drift) => {
    const v = Body.getVelocity(b);
    if (Math.hypot(v.x, v.y) > 1e-5) v.x += drift * (DT / 1000) * (BASE / 1000) * SCALE / 2;
    const magnitude = Math.hypot(v.x, v.y);
    const drop = ACCEL * (DT / 1000) * (BASE / 1000) * SCALE / 2;
    const f = magnitude > drop ? (magnitude - drop) / magnitude : 0;
    Body.setVelocity(b, {x: v.x * f, y: v.y * f});
  };
  function simulateShot(discs, shooter, aim, weight = 100, drift = 0) {
    if (!discs[shooter] || discs[shooter].s !== 'shooting') throw Error('Select an unplayed disc.');
    if (!Number.isFinite(weight) || weight < 50 || weight > 220) throw Error('Invalid shot weight.');
    if (!Number.isFinite(drift) || Math.abs(drift) > 15) throw Error('Invalid court drift.');
    const start = center(discs[shooter]), target = {x: aim.x + 4, y: aim.y + 4};
    const dx = target.x - start.x, dy = target.y - start.y, length = Math.hypot(dx, dy);
    if (!Number.isFinite(length) || length < .01) throw Error('Choose a valid aim point.');
    const end = {x:start.x + dx * weight/100, y:start.y + dy * weight/100};
    const engine = Engine.create({enableSleeping:false,positionIterations:12,velocityIterations:12,gravity:{x:0,y:0,scale:0}});
    const bodies = new Map(), out = new Set(), contacts = new Set();
    const live = discs.map((d,i) => d.s === 'court' || i === shooter ? i : -1).filter(i => i >= 0);
    for (const i of live) {
      const p = center(discs[i]);
      const b = Bodies.circle(p.x*SCALE,p.y*SCALE,3*SCALE,{label:String(i), restitution:.86, friction:.012, frictionStatic:0, frictionAir:0, slop:.015*SCALE},48);
      Body.setMass(b,1);
      bodies.set(i,b);
    }
    Composite.add(engine.world,[...bodies.values()]);
    const launch = bodies.get(shooter), v = Math.sqrt(2*ACCEL*length*weight/100)*SCALE*BASE/1000;
    Body.setVelocity(launch,{x:dx/length*v,y:dy/length*v});
    let movingBefore = new Set();
    Events.on(engine,'collisionStart',e => {
      for (const {bodyA,bodyB} of e.pairs) {
        const a=Number(bodyA.label),b=Number(bodyB.label);
        if(movingBefore.has(a)||movingBefore.has(b)) contacts.add([Math.min(a,b),Math.max(a,b)].join(':'));
      }
    });
    const position = b => ({x:b.position.x/SCALE,y:b.position.y/SCALE});
    const frame = () => discs.map((d,i) => bodies.has(i)&&!out.has(i)?position(bodies.get(i)):null);
    const frames=[frame()];
    let settled=false;
    for(let step=0;step<240*10;step++) {
      movingBefore=new Set([...bodies].filter(([i,b])=>!out.has(i)&&speed(b)>1e-5).map(([i])=>i));
      for(const [i,b] of bodies) if(!out.has(i)) brake(b, drift);
      Engine.update(engine,DT);
      for(const [i,b] of bodies) if(!out.has(i)) {
        brake(b, drift);
        // Edge exit: no invisible wall or bounce. Remove as soon as the centre crosses.
        if(off(position(b))) {out.add(i);Composite.remove(engine.world,b);}
      }
      frames.push(frame());
      if([...bodies].every(([i,b])=>out.has(i)||speed(b)<1e-5)) {settled=true;break;}
    }
    if(!settled) throw Error('Motion did not settle. Try another shot.');
    // For a contact-free shot, remove tiny integration round-off at the mathematical endpoint.
    if(drift===0&&!contacts.size&&!out.has(shooter)&&!off(end)&&Math.hypot(position(launch).x-end.x,position(launch).y-end.y)<.03) {
      Body.setPosition(launch,{x:end.x*SCALE,y:end.y*SCALE});frames[frames.length-1]=frame();
    }
    const finalDiscs=discs.map(d=>({...d}));
    for(const [i,b] of bodies) {
      const p=position(b);
      // A disc touching the far deadline is still in play. Short discs are removed on settling.
      const dead=out.has(i)||off(p)||p.y>166+3+.4375;
      finalDiscs[i]={s:dead?'out':'court',x:p.x-4,y:p.y-4};
    }
    const removed=live.filter(i=>finalDiscs[i].s==='out');
    Engine.clear(engine);
    return {frames,stepMs:DT,finalDiscs,live,contacts:[...contacts].map(s=>s.split(':').map(Number)),removed};
  }
  return {simulateShot,center,version:Matter.version};
});
