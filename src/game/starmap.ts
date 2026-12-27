/**
 * The star map: every planet as a small lit model on its own canvas.
 * Hovering a body lights it, swells it and zooms the camera in around it; the
 * React shell shows the briefing for whatever is hovered or held.
 */
import { ArcRotateCamera } from '@babylonjs/core/Cameras/arcRotateCamera';
import '@babylonjs/core/Culling/ray';
import { Engine } from '@babylonjs/core/Engines/engine';
import { HemisphericLight } from '@babylonjs/core/Lights/hemisphericLight';
import { PointLight } from '@babylonjs/core/Lights/pointLight';
import { DynamicTexture } from '@babylonjs/core/Materials/Textures/dynamicTexture';
import { StandardMaterial } from '@babylonjs/core/Materials/standardMaterial';
import { Color3, Color4 } from '@babylonjs/core/Maths/math.color';
import { Matrix, Vector3 } from '@babylonjs/core/Maths/math.vector';
import { CreateDisc } from '@babylonjs/core/Meshes/Builders/discBuilder';
import { CreatePlane } from '@babylonjs/core/Meshes/Builders/planeBuilder';
import { CreateSphere } from '@babylonjs/core/Meshes/Builders/sphereBuilder';
import { CreateTorus } from '@babylonjs/core/Meshes/Builders/torusBuilder';
import type { Mesh } from '@babylonjs/core/Meshes/mesh';
import { Scene } from '@babylonjs/core/scene';
import { PLANETS, type PlanetInfo } from './content';

export type PlanetStatus = 'open' | 'done' | 'locked' | 'off-route';

interface Body {
  info: PlanetInfo;
  mesh: Mesh;
  material: StandardMaterial;
  marker: Mesh;
  label: HTMLDivElement;
  home: Vector3;
  grow: number;
  status: PlanetStatus;
  screen: { x: number; y: number; r: number };
}

/** Whole-system view, and how far hovering pulls in. The pair keeps the hovered world under the cursor. */
const REST_RADIUS = 62;
const FOCUS_RADIUS = 50;
const FOCUS_PULL = 1 - FOCUS_RADIUS / REST_RADIUS;

function seeded(seed: number): () => number {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = Math.imul(s ^ (s >>> 15), s | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function paintPlanet(ctx: CanvasRenderingContext2D, info: PlanetInfo, w: number, h: number): void {
  const rand = seeded(info.id.length * 7919 + info.id.charCodeAt(0) * 131 + info.id.charCodeAt(1));
  const [a, b, c] = info.colors;
  ctx.fillStyle = a;
  ctx.fillRect(0, 0, w, h);
  const blob = (color: string, count: number, min: number, max: number, alpha: number, yMin = 0, yMax = 1): void => {
    ctx.fillStyle = color;
    for (let i = 0; i < count; i++) {
      ctx.globalAlpha = alpha * (0.5 + rand() * 0.5);
      const x = rand() * w;
      const y = (yMin + rand() * (yMax - yMin)) * h;
      const r = min + rand() * (max - min);
      for (const ox of [-w, 0, w]) {
        ctx.beginPath();
        ctx.ellipse(x + ox, y, r * (1 + rand()), r, rand() * Math.PI, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.globalAlpha = 1;
  };
  if (info.kind === 'gas' || info.kind === 'ice') {
    const bands = info.kind === 'gas' ? 26 : 12;
    for (let i = 0; i < bands; i++) {
      const y = (i / bands) * h;
      ctx.globalAlpha = info.kind === 'gas' ? 0.55 + rand() * 0.4 : 0.25 + rand() * 0.2;
      ctx.fillStyle = [a, b, c][Math.floor(rand() * 3)];
      ctx.fillRect(0, y + (rand() - 0.5) * 6, w, h / bands + rand() * 8);
    }
    ctx.globalAlpha = 1;
    blob(c, 30, 2, 9, 0.25);
    if (info.id === 'jupiter') {
      ctx.fillStyle = '#b5482e';
      ctx.beginPath();
      ctx.ellipse(w * 0.3, h * 0.64, 34, 17, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = '#e8c9a2';
      ctx.lineWidth = 3;
      ctx.stroke();
    }
  } else if (info.kind === 'earth') {
    blob(b, 26, 14, 46, 0.95, 0.16, 0.84);
    blob('#8a7a4e', 14, 6, 20, 0.7, 0.25, 0.75);
    ctx.fillStyle = c;
    ctx.fillRect(0, 0, w, h * 0.07);
    ctx.fillRect(0, h * 0.93, w, h * 0.07);
    blob('#ffffff', 46, 6, 30, 0.33);
  } else {
    blob(b, 60, 4, 26, 0.6);
    blob(c, 40, 2, 14, 0.4);
    if (info.kind === 'moon' || info.id === 'mercury') {
      ctx.strokeStyle = 'rgba(30,30,30,0.5)';
      for (let i = 0; i < 46; i++) {
        ctx.lineWidth = 1 + rand() * 2;
        ctx.beginPath();
        ctx.arc(rand() * w, rand() * h, 2 + rand() * 11, 0, Math.PI * 2);
        ctx.stroke();
      }
    }
    if (info.id === 'mars') {
      ctx.fillStyle = '#f3e7dc';
      ctx.fillRect(0, 0, w, h * 0.05);
      ctx.fillRect(0, h * 0.95, w, h * 0.05);
    }
    if (info.id === 'pluto') {
      ctx.fillStyle = '#f2e9d8';
      ctx.beginPath();
      ctx.arc(w * 0.46, h * 0.5, 30, 0, Math.PI * 2);
      ctx.arc(w * 0.54, h * 0.5, 30, 0, Math.PI * 2);
      ctx.moveTo(w * 0.4, h * 0.56);
      ctx.lineTo(w * 0.5, h * 0.8);
      ctx.lineTo(w * 0.6, h * 0.56);
      ctx.fill();
    }
  }
}

const STATUS_STYLE: Record<PlanetStatus, { color: string; text: string }> = {
  open: { color: '#ffc45a', text: 'UNLOCKED' },
  done: { color: '#7fe08a', text: 'CLEARED' },
  locked: { color: '#8a8f99', text: 'LOCKED' },
  'off-route': { color: '#5c6370', text: 'OFF ROUTE' },
};

export class StarMap {
  private readonly engine: Engine;
  private readonly scene: Scene;
  private readonly camera: ArcRotateCamera;
  private readonly bodies = new Map<string, Body>();
  private pointer: { x: number; y: number } | null = null;
  private hovered: string | null = null;
  private selected: string | null = null;
  private time = 0;
  private running = false;
  /** Map view leaves room for the briefing panel on the right; the title view drops the system below the logo. */
  private readonly mapTarget = new Vector3(13, -0.4, 0);
  private readonly titleTarget = new Vector3(2, 16, 0);
  private restTarget = this.titleTarget;
  private readonly listeners: [string, EventListener][];
  private readonly onResize = (): void => this.engine.resize();

  constructor(
    private readonly canvas: HTMLCanvasElement,
    private readonly labels: HTMLElement,
    private readonly callbacks: { onHover(id: string | null): void; onPick(id: string): void },
  ) {
    this.engine = new Engine(canvas, true, { preserveDrawingBuffer: false, stencil: false });
    const scene = (this.scene = new Scene(this.engine));
    scene.clearColor = new Color4(0.012, 0.014, 0.03, 1);
    scene.skipPointerMovePicking = true;
    scene.skipPointerDownPicking = true;
    scene.skipPointerUpPicking = true;
    this.camera = new ArcRotateCamera('map', -Math.PI / 2, 1.2, REST_RADIUS, this.restTarget.clone(), scene);
    this.camera.fov = 0.72;
    this.camera.minZ = 0.5;
    this.camera.maxZ = 900;
    new HemisphericLight('fill', new Vector3(0.2, 1, -0.4), scene).intensity = 0.32;
    const sunLight = new PointLight('sun', new Vector3(-34, 2, -6), scene);
    sunLight.intensity = 1.6;
    sunLight.diffuse = new Color3(1, 0.93, 0.8);

    this.buildSky();
    this.buildSun();
    for (const info of PLANETS) this.buildPlanet(info);

    this.listeners = [
      ['pointermove', ((event: PointerEvent) => {
        const box = canvas.getBoundingClientRect();
        this.pointer = { x: event.clientX - box.left, y: event.clientY - box.top };
      }) as EventListener],
      ['pointerleave', () => (this.pointer = null)],
      ['click', () => this.hovered && this.callbacks.onPick(this.hovered)],
    ];
    for (const [type, listener] of this.listeners) canvas.addEventListener(type, listener);
    scene.onBeforeRenderObservable.add(() => this.animate(this.engine.getDeltaTime() / 1000));
    window.addEventListener('resize', this.onResize);
    this.setActive(true);
  }

  setStatus(status: Record<string, PlanetStatus>): void {
    for (const [id, body] of this.bodies) {
      const next = status[id] ?? 'locked';
      body.status = next;
      const style = STATUS_STYLE[next];
      const dim = next === 'locked' || next === 'off-route';
      body.material.diffuseColor = dim ? new Color3(0.45, 0.47, 0.54) : Color3.White();
      (body.marker.material as StandardMaterial).emissiveColor = Color3.FromHexString(style.color);
      body.marker.isVisible = next === 'open' || next === 'done';
      (body.label.children[0] as HTMLElement).style.color = dim ? '#9aa1ad' : '#f2e6cf';
      const tag = body.label.children[1] as HTMLElement;
      tag.textContent = style.text;
      tag.style.color = style.color;
    }
  }

  select(id: string | null): void {
    this.selected = id;
  }

  setView(view: 'title' | 'map'): void {
    this.restTarget = view === 'title' ? this.titleTarget : this.mapTarget;
  }

  setActive(active: boolean): void {
    if (active === this.running) return;
    this.running = active;
    if (active) {
      this.engine.resize();
      this.engine.runRenderLoop(() => this.scene.render());
    } else {
      this.engine.stopRenderLoop();
    }
  }

  dispose(): void {
    window.removeEventListener('resize', this.onResize);
    for (const [type, listener] of this.listeners) this.canvas.removeEventListener(type, listener);
    for (const body of this.bodies.values()) body.label.remove();
    this.engine.stopRenderLoop();
    this.scene.dispose();
    this.engine.dispose();
  }

  private animate(dt: number): void {
    this.time += dt;
    const { camera, engine } = this;
    const width = engine.getRenderWidth();
    const height = engine.getRenderHeight();
    const cssScale = this.canvas.clientWidth / Math.max(1, width);
    const viewport = camera.viewport.toGlobal(width, height);
    const transform = this.scene.getTransformMatrix();
    const perUnit = height / 2 / Math.tan(camera.fov / 2);

    let nearest: string | null = null;
    let nearestDistance = Infinity;
    for (const body of this.bodies.values()) {
      const { info, mesh } = body;
      if (info.parent) {
        const parent = this.bodies.get(info.parent)!;
        const angle = this.time * 0.35;
        body.home.set(parent.home.x + Math.cos(angle) * 2.3, parent.home.y + 0.6 + Math.sin(angle) * 0.25, parent.home.z + Math.sin(angle) * 2.3);
      }
      mesh.position.copyFrom(body.home);
      mesh.position.y += Math.sin(this.time * 0.6 + info.orbit) * 0.08;
      mesh.rotation.y += dt * info.spin * 0.35;
      const lit = info.id === this.hovered || (info.id === this.selected && !this.hovered);
      body.grow += ((lit ? 1 : 0) - body.grow) * Math.min(1, dt * 8);
      const scale = 1 + body.grow * (info.id === this.hovered ? 0.34 : 0.14);
      mesh.scaling.set(scale, scale, scale);
      const glow = 0.05 + body.grow * 0.4;
      body.material.emissiveColor.set(glow, glow, glow * 0.95);
      body.marker.position.copyFrom(mesh.position);
      body.marker.rotation.y += dt * 0.5;
      body.marker.scaling.setAll(scale);

      const projected = Vector3.Project(mesh.position, Matrix.IdentityReadOnly, transform, viewport);
      const radius = (info.size * scale * perUnit) / Math.max(1, Vector3.Distance(camera.position, mesh.position));
      body.screen = { x: projected.x * cssScale, y: projected.y * cssScale, r: radius * cssScale };
      // Moons carry their name above, so it never sits on top of the parent's.
      const labelY = info.parent ? body.screen.y - body.screen.r - 34 : body.screen.y + body.screen.r + 7;
      body.label.style.transform = `translate(${body.screen.x.toFixed(1)}px, ${labelY.toFixed(1)}px) translate(-50%, 0)`;
      body.label.style.opacity = this.hovered && this.hovered !== info.id ? '0.55' : '1';
      if (this.pointer) {
        const distance = Math.hypot(this.pointer.x - body.screen.x, this.pointer.y - body.screen.y);
        if (distance < Math.max(body.screen.r * 1.3, 24) && distance < nearestDistance) {
          nearest = info.id;
          nearestDistance = distance;
        }
      }
    }
    if (nearest !== this.hovered) {
      this.hovered = nearest;
      this.canvas.style.cursor = nearest ? 'pointer' : 'default';
      this.callbacks.onHover(nearest);
    }

    // Zooming in by r/R while moving the target (1 - r/R) of the way leaves the hovered world where the cursor is.
    const focus = this.hovered ? this.bodies.get(this.hovered) : undefined;
    const target = focus ? Vector3.Lerp(this.restTarget, focus.home, FOCUS_PULL) : this.restTarget;
    const ease = Math.min(1, dt * 4);
    camera.target.addInPlace(target.subtract(camera.target).scale(ease));
    camera.radius += ((focus ? FOCUS_RADIUS : REST_RADIUS) - camera.radius) * ease;
  }

  private buildSky(): void {
    const texture = new DynamicTexture('stars', { width: 2048, height: 1024 }, this.scene, false);
    const ctx = texture.getContext() as unknown as CanvasRenderingContext2D;
    ctx.fillStyle = '#04050b';
    ctx.fillRect(0, 0, 2048, 1024);
    const rand = seeded(1873);
    for (let i = 0; i < 16; i++) {
      const g = ctx.createRadialGradient(rand() * 2048, rand() * 1024, 0, rand() * 2048, rand() * 1024, 240 + rand() * 300);
      g.addColorStop(0, `rgba(${40 + rand() * 50},${30 + rand() * 40},${70 + rand() * 60},0.16)`);
      g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 2048, 1024);
    }
    for (let i = 0; i < 2600; i++) {
      const v = 150 + rand() * 105;
      ctx.fillStyle = `rgba(${v},${v},${Math.min(255, v + rand() * 40)},${0.35 + rand() * 0.65})`;
      const size = rand() < 0.04 ? 2.4 : rand() < 0.3 ? 1.5 : 0.9;
      ctx.fillRect(rand() * 2048, rand() * 1024, size, size);
    }
    texture.update();
    const material = new StandardMaterial('sky', this.scene);
    material.emissiveTexture = texture;
    material.disableLighting = true;
    material.backFaceCulling = false;
    const sky = CreateSphere('sky', { diameter: 700, segments: 24 }, this.scene);
    sky.material = material;
    sky.isPickable = false;
  }

  private buildSun(): void {
    const material = new StandardMaterial('sun', this.scene);
    material.emissiveColor = new Color3(1, 0.8, 0.42);
    material.disableLighting = true;
    const sun = CreateSphere('sun', { diameter: 13, segments: 32 }, this.scene);
    sun.position.set(-34, 0, 2);
    sun.material = material;
    sun.isPickable = false;
    const texture = new DynamicTexture('corona', 256, this.scene, false);
    const ctx = texture.getContext() as unknown as CanvasRenderingContext2D;
    const g = ctx.createRadialGradient(128, 128, 30, 128, 128, 128);
    g.addColorStop(0, 'rgba(255,200,110,0.9)');
    g.addColorStop(0.4, 'rgba(255,140,50,0.28)');
    g.addColorStop(1, 'rgba(255,100,20,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 256, 256);
    texture.update();
    texture.hasAlpha = true;
    const glow = new StandardMaterial('corona', this.scene);
    glow.emissiveTexture = texture;
    glow.opacityTexture = texture;
    glow.disableLighting = true;
    glow.alphaMode = 1;
    const corona = CreatePlane('corona', { size: 44 }, this.scene);
    corona.position.copyFrom(sun.position);
    corona.billboardMode = 7;
    corona.material = glow;
    corona.isPickable = false;
    // Drawn after everything else, so the glow lies evenly over the whole disc instead of cutting through it.
    corona.renderingGroupId = 1;
  }

  private buildPlanet(info: PlanetInfo): void {
    const { scene } = this;
    const texture = new DynamicTexture(`tex-${info.id}`, { width: 512, height: 256 }, scene, true);
    paintPlanet(texture.getContext() as unknown as CanvasRenderingContext2D, info, 512, 256);
    texture.update();
    const material = new StandardMaterial(`mat-${info.id}`, scene);
    material.diffuseTexture = texture;
    material.specularColor = new Color3(0.08, 0.08, 0.1);
    material.emissiveTexture = texture;
    material.emissiveColor = new Color3(0.05, 0.05, 0.05);
    const mesh = CreateSphere(info.id, { diameter: info.size * 2, segments: 40 }, scene);
    mesh.material = material;
    mesh.rotation.z = info.id === 'uranus' ? 1.45 : 0.18;
    const home = new Vector3(info.orbit, 0, Math.sin(info.orbit * 0.21) * 2.2);

    if (info.rings) {
      const ringTexture = new DynamicTexture('rings', 256, scene, true);
      const ctx = ringTexture.getContext() as unknown as CanvasRenderingContext2D;
      for (let r = 127; r > 62; r--) {
        ctx.strokeStyle = `rgba(${214 - (r % 9) * 6},${190 - (r % 7) * 6},${140 - (r % 5) * 6},${r % 11 === 0 ? 0.08 : 0.72})`;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(128, 128, r, 0, Math.PI * 2);
        ctx.stroke();
      }
      ringTexture.update();
      ringTexture.hasAlpha = true;
      const ringMaterial = new StandardMaterial('rings', scene);
      ringMaterial.diffuseTexture = ringTexture;
      ringMaterial.emissiveTexture = ringTexture;
      ringMaterial.useAlphaFromDiffuseTexture = true;
      ringMaterial.backFaceCulling = false;
      ringMaterial.specularColor = Color3.Black();
      const rings = CreateDisc('rings', { radius: info.size * 2.25, tessellation: 64 }, scene);
      rings.material = ringMaterial;
      rings.rotation.x = Math.PI / 2 - 0.42;
      rings.parent = mesh;
      rings.isPickable = false;
    }

    const markerMaterial = new StandardMaterial(`marker-${info.id}`, scene);
    markerMaterial.disableLighting = true;
    markerMaterial.emissiveColor = Color3.FromHexString('#ffc45a');
    const marker = CreateTorus(`marker-${info.id}`, { diameter: info.size * 2 + (info.rings ? 6.2 : 1.3), thickness: 0.07, tessellation: 72 }, scene);
    marker.material = markerMaterial;
    marker.rotation.x = 0.35;
    marker.isPickable = false;
    marker.isVisible = false;

    const label = document.createElement('div');
    label.style.cssText = 'position:absolute;left:0;top:0;text-align:center;white-space:nowrap;pointer-events:none;will-change:transform;text-shadow:0 1px 3px #000,0 0 10px #000;transition:opacity .2s';
    const name = document.createElement('div');
    name.className = 'eow-display';
    name.style.cssText = 'font-size:15px;line-height:1.05';
    name.textContent = info.name.toUpperCase();
    const tag = document.createElement('div');
    tag.style.cssText = 'font:700 9px ui-monospace,Menlo,Consolas,monospace;letter-spacing:.22em;margin-top:2px';
    label.append(name, tag);
    this.labels.append(label);

    this.bodies.set(info.id, { info, mesh, material, marker, label, home, grow: 0, status: 'locked', screen: { x: -999, y: -999, r: 0 } });
  }
}
