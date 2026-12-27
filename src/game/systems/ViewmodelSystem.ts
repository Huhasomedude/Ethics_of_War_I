/**
 * First-person Silicon Carbide chassis hands + all 10 Ethics of War weapons.
 *
 * Slot 1 (Huerfano .45) uses the combined `fp_huerfano45.glb` rig with BVH-wrapped
 * finger gripping and authored Blender clips (Hands_Idle, Hands_Fire, Hands_Reload,
 * Hands_Draw).
 *
 * Slots 2–0 each mount their own Blender-authored weapon model + the standalone
 * Silicon Carbide chassis hands rig (`fp_hands.glb`) posed cleanly in `Pose_RifleGrip`,
 * while animating every weapon's real Blender sub-parts live:
 *   - Cucharas Stoper:       S12_Pump & S12_Trigger clips
 *   - Daisy Powerline 880:   hinged `pump_arm` swing, live `gauge_needle` (0..10 pumps),
 *                            reciprocating `bolt` & visible `pellet` during 5 s load
 *   - Trinchera Nailer:      reciprocating striker `bolt`
 *   - La Veta Lamp:          spinning arc exciter `rotor`
 *   - Spanish Peaks Twins:   counter-rotating triple-barrel clusters `barrel_l` & `barrel_r`
 *   - Raton Thumper:         60° indexing 6-chamber `drum`
 *   - Ring Auger:            high-RPM spinning tungsten saw `ring`
 *   - Kuiper Lance:          spinning cryo-focus `lens`
 *   - Vector State Ray:      dual counter-rotating `gyro_a` / `gyro_b` + pulsing `core`
 */
import { Constants } from '@babylonjs/core/Engines/constants';
import { HemisphericLight } from '@babylonjs/core/Lights/hemisphericLight';
import { DynamicTexture } from '@babylonjs/core/Materials/Textures/dynamicTexture';
import { StandardMaterial } from '@babylonjs/core/Materials/standardMaterial';
import { Color3 } from '@babylonjs/core/Maths/math.color';
import { Quaternion, Vector3 } from '@babylonjs/core/Maths/math.vector';
import { CreateCylinder } from '@babylonjs/core/Meshes/Builders/cylinderBuilder';
import { CreatePlane } from '@babylonjs/core/Meshes/Builders/planeBuilder';
import type { AbstractMesh } from '@babylonjs/core/Meshes/abstractMesh';
import type { Mesh } from '@babylonjs/core/Meshes/mesh';
import { TransformNode } from '@babylonjs/core/Meshes/transformNode';
import type { AnimationGroup } from '@babylonjs/core/Animations/animationGroup';
import type { AssetContainer } from '@babylonjs/core/assetContainer';
import type { CombatFramework, FirstPersonParts, FrameInfo, SoundDefinition, System } from '../../../engine';
import type { GameAssets, WeaponId } from '../assets';
import { SOUNDS } from '../content';
import type { ArsenalSystem } from './ArsenalSystem';

const VIEW_GROUP = 1;

interface RestPose {
  pos: [number, number, number];
  rot: [number, number, number];
  scale: number;
  handPos?: [number, number, number];
  handRot?: [number, number, number];
  flashColor?: string;
  flashScale?: number;
}

/** Tailored camera-space framing for each weapon so every silhouette reads heroically in FP. */
const POSES: Record<WeaponId, RestPose> = {
  'huerfano-45':         { pos: [0.100, -0.122, 0.272], rot: [0.0, -0.012, 0.0], scale: 1.0,  flashColor: '#ffd9a0', flashScale: 1.0 },
  'cucharas-stoper':     { pos: [0.160, -0.162, 0.240], rot: [0.01, -0.03, 0.01], scale: 0.90, handPos: [-0.020, 0.032, 0.135], handRot: [0.04, -0.06, 0.06], flashColor: '#ffb566', flashScale: 1.55 },
  'powerline-880':       { pos: [0.158, -0.182, 0.255], rot: [0.015, -0.035, 0.015], scale: 0.92, handPos: [-0.024, 0.045, 0.150], handRot: [0.05, -0.08, 0.05], flashColor: '#e8f6ff', flashScale: 1.25 },
  'trinchera-nailer':    { pos: [0.164, -0.172, 0.285], rot: [0.01, -0.025, 0.0], scale: 0.92, handPos: [-0.022, 0.036, 0.120], handRot: [0.03, -0.06, 0.04], flashColor: '#ffbe55', flashScale: 0.95 },
  'la-veta-lamp':        { pos: [0.172, -0.190, 0.275], rot: [0.01, -0.03, 0.0], scale: 0.90, handPos: [-0.026, 0.048, 0.135], handRot: [0.04, -0.06, 0.04], flashColor: '#58dcff', flashScale: 1.35 },
  'spanish-peaks-twins': { pos: [0.182, -0.200, 0.265], rot: [0.02, -0.04, 0.01], scale: 0.85, handPos: [-0.035, 0.052, 0.145], handRot: [0.05, -0.08, 0.04], flashColor: '#ff903a', flashScale: 1.45 },
  'raton-thumper':       { pos: [0.172, -0.185, 0.270], rot: [0.015, -0.03, 0.0], scale: 0.88, handPos: [-0.025, 0.045, 0.135], handRot: [0.04, -0.06, 0.04], flashColor: '#ff8a28', flashScale: 1.50 },
  'ring-auger':          { pos: [0.174, -0.178, 0.270], rot: [0.01, -0.03, 0.0], scale: 0.88, handPos: [-0.025, 0.040, 0.135], handRot: [0.04, -0.06, 0.04], flashColor: '#ffaa22', flashScale: 1.25 },
  'kuiper-lance':        { pos: [0.164, -0.184, 0.248], rot: [0.01, -0.03, 0.0], scale: 0.88, handPos: [-0.022, 0.046, 0.148], handRot: [0.04, -0.07, 0.05], flashColor: '#5cf0ff', flashScale: 1.30 },
  'vector-state-ray':    { pos: [0.186, -0.206, 0.252], rot: [0.015, -0.035, 0.0], scale: 0.82, handPos: [-0.036, 0.056, 0.150], handRot: [0.05, -0.08, 0.05], flashColor: '#b45cff', flashScale: 2.10 },
};

interface Shell { mesh: Mesh; velocity: Vector3; spin: Vector3; left: number }

interface WeaponRig {
  id: WeaponId;
  holder: TransformNode;
  muzzle: TransformNode;
  parts: Map<string, TransformNode>;
  clips: Map<string, AnimationGroup>;
  basePos: Map<string, Vector3>;
  baseRot: Map<string, Quaternion>;
}

export class ViewmodelSystem implements System {
  readonly id = 'viewmodel';
  readonly requires = ['render', 'weapons', 'arsenal'];

  private anchor: TransformNode | null = null;
  private activeId: WeaponId = 'huerfano-45';

  // Slot 1 combined rig (SiC hands + Huerfano .45)
  private huerfanoHolder: TransformNode | null = null;
  private readonly huerfanoClips = new Map<string, AnimationGroup>();
  private huerfanoCurrent: AnimationGroup | null = null;
  private huerfanoOneShot = 0;

  // Standalone SiC hands for Slots 2-0
  private handsHolder: TransformNode | null = null;
  private readonly weaponRigs = new Map<WeaponId, WeaponRig>();

  // Procedural kick/draw/part motion for weapons 2-0
  private recoilKick = 0;
  private recoilPitch = 0;
  private drawAnim = 0;
  private reloadTilt = 0;
  private boltKick = 0;
  private drumAngle = 0;
  private drumTarget = 0;
  private ringHideLeft = 0;
  private gaugeSmoothed = 0;
  private time = 0;

  // Shared muzzle flash & ejected brass
  private flash: Mesh | null = null;
  private flashMat: StandardMaterial | null = null;
  private flashLeft = 0;
  private readonly shells: Shell[] = [];
  private nextShell = 0;
  private cues: { at: number; sound: SoundDefinition }[] = [];

  // Camera sway & walk bob
  private lastYaw = 0;
  private lastPitch = 0;
  private sway = { yaw: 0, pitch: 0 };
  private bobPhase = 0;
  private bobAmount = 0;

  private readonly unsubscribe: (() => void)[] = [];

  constructor(
    private readonly parts: FirstPersonParts,
    private readonly combat: CombatFramework,
    private readonly arsenal: ArsenalSystem,
  ) {}

  attach(assets: GameAssets): void {
    const scene = this.parts.renderer.scene;
    const camera = scene.getCameraByName('first-person') ?? scene.activeCamera;
    const anchor = new TransformNode('viewmodel', scene);
    anchor.parent = camera;
    this.anchor = anchor;

    const allViewMeshes: AbstractMesh[] = [];
    const prepContainer = (container: AssetContainer, parent: TransformNode): void => {
      container.addAllToScene();
      for (const node of container.rootNodes) node.parent = parent;
      for (const mesh of container.meshes) {
        mesh.renderingGroupId = VIEW_GROUP;
        mesh.alwaysSelectAsActiveMesh = true;
        mesh.isPickable = false;
        mesh.applyFog = false;
        allViewMeshes.push(mesh);
      }
      for (const g of container.animationGroups) g.stop();
    };

    // 1) Slot 1: combined Silicon Carbide hands + Huerfano .45
    const hHolder = new TransformNode('vm-huerfano-45', scene);
    hHolder.parent = anchor;
    prepContainer(assets.viewmodel, hHolder);
    for (const group of assets.viewmodel.animationGroups) this.huerfanoClips.set(group.name, group);
    this.huerfanoHolder = hHolder;

    // 2) Standalone Silicon Carbide chassis hands rig (shown whenever Slots 2-0 are active)
    const handsHolder = new TransformNode('vm-sic-hands', scene);
    handsHolder.parent = anchor;
    prepContainer(assets.hands, handsHolder);
    const riflePose = assets.hands.animationGroups.find((g) => g.name === 'Pose_RifleGrip')
      ?? assets.hands.animationGroups.find((g) => g.name === 'Pose_Grip');
    if (riflePose) {
      riflePose.start(false, 1, riflePose.from, riflePose.to, false);
      riflePose.goToFrame(riflePose.from);
      riflePose.pause();
    }
    this.handsHolder = handsHolder;

    // 3) Slots 2–0 Blender weapons
    const entries = Object.entries(assets.weapons) as [Exclude<WeaponId, 'huerfano-45'>, AssetContainer][];
    for (const [id, container] of entries) {
      const holder = new TransformNode(`vm-${id}`, scene);
      holder.parent = anchor;
      prepContainer(container, holder);
      const pose = POSES[id];
      holder.scaling.setAll(pose.scale);

      const parts = new Map<string, TransformNode>();
      const basePos = new Map<string, Vector3>();
      const baseRot = new Map<string, Quaternion>();
      for (const node of [...container.transformNodes, ...container.meshes]) {
        parts.set(node.name, node);
        basePos.set(node.name, node.position.clone());
        baseRot.set(
          node.name,
          node.rotationQuaternion ? node.rotationQuaternion.clone() : Quaternion.FromEulerVector(node.rotation),
        );
      }
      const clips = new Map<string, AnimationGroup>();
      for (const g of container.animationGroups) clips.set(g.name, g);
      const muzzle = parts.get('socket_muzzle') ?? holder;
      holder.setEnabled(false);
      this.weaponRigs.set(id, { id, holder, muzzle, parts, clips, basePos, baseRot });
    }

    // Dedicated crisp fill light on the SiC hands & weapons so metallic ceramic & brass gleam everywhere
    const fill = new HemisphericLight('viewmodel-fill', new Vector3(-0.35, 1, -0.3), scene);
    fill.intensity = 0.85;
    fill.groundColor = new Color3(0.32, 0.28, 0.26);
    fill.includedOnlyMeshes = allViewMeshes;

    const hMuzzle = assets.viewmodel.transformNodes.find((n) => n.name === 'socket_muzzle') ?? hHolder;
    this.flash = this.createFlash(hMuzzle);
    this.createShells(anchor);

    const { controller } = this.combat.weapons;
    this.unsubscribe.push(
      controller.onFired.subscribe(() => this.onFired()),
      controller.onReloadStarted.subscribe(() => this.onReloadStarted()),
      controller.onSwitched.subscribe((w) => this.selectView(w.id as WeaponId)),
      controller.onEmpty.subscribe(() => {
        if (controller.current.id !== 'powerline-880') controller.reload();
      }),
    );

    this.arsenal.events.onPowerlineFire.add((pumps) => {
      this.recoilKick = Math.min(0.11, 0.03 + pumps * 0.008);
      this.recoilPitch = 0.08 + pumps * 0.018;
      this.triggerFlash('#e8f6ff', 0.85 + pumps * 0.1);
    });
    this.arsenal.events.onNailFire.add(() => {
      this.boltKick = 1.0;
    });
    this.arsenal.events.onThumperFire.add(() => {
      this.drumTarget += Math.PI / 3;
      this.recoilKick = 0.08;
      this.recoilPitch = 0.16;
    });
    this.arsenal.events.onRingFire.add(() => {
      this.ringHideLeft = 0.35;
      this.recoilKick = 0.05;
      this.recoilPitch = 0.08;
    });
    this.arsenal.events.onVectorFire.add(() => {
      this.recoilKick = 0.095;
      this.recoilPitch = 0.14;
      this.triggerFlash('#c468ff', 2.4);
    });

    this.selectView(controller.current.id as WeaponId);
  }

  present(): void {
    if (!this.anchor) return;
    if (this.activeId === 'huerfano-45') this.playHuerfano('Hands_Draw');
    else this.drawAnim = 1.0;
  }

  update({ delta, paused }: FrameInfo): void {
    const { anchor } = this;
    if (!anchor || paused) return;
    this.time += delta;
    const { controller } = this.combat.weapons;
    const id = controller.current.id as WeaponId;
    if (id !== this.activeId) this.selectView(id);

    // Slot 1 clip completion & auto-reload
    if (id === 'huerfano-45') {
      if (this.huerfanoOneShot > 0 && (this.huerfanoOneShot -= delta) <= 0) this.playHuerfano('Hands_Idle', true);
    }
    const ammo = controller.ammo;
    if (id !== 'powerline-880' && id !== 'vector-state-ray' && ammo && ammo.magazine <= 0 && ammo.reserve > 0 && controller.reloadProgress === null) {
      controller.reload();
    }

    for (const cue of this.cues) if ((cue.at -= delta) <= 0) this.parts.audio.play(cue.sound);
    this.cues = this.cues.filter((cue) => cue.at > 0);

    // Decay procedural motion
    this.recoilKick *= Math.exp(-delta * 14);
    this.recoilPitch *= Math.exp(-delta * 11);
    this.drawAnim = Math.max(0, this.drawAnim - delta * 2.8);
    this.boltKick = Math.max(0, this.boltKick - delta * 16);
    this.ringHideLeft = Math.max(0, this.ringHideLeft - delta);
    const reloading = controller.reloadProgress !== null || (id === 'powerline-880' && this.arsenal.snapshot().powerline.loading);
    this.reloadTilt += ((reloading ? 1 : 0) - this.reloadTilt) * Math.min(1, delta * 8);

    // Sway & walk bob
    const { yaw, pitch } = this.parts.player.view;
    let dYaw = yaw - this.lastYaw;
    if (dYaw > Math.PI) dYaw -= Math.PI * 2;
    if (dYaw < -Math.PI) dYaw += Math.PI * 2;
    const dPitch = pitch - this.lastPitch;
    this.lastYaw = yaw;
    this.lastPitch = pitch;
    const follow = 1 - Math.exp(-delta * 9);
    this.sway.yaw += (Math.max(-0.07, Math.min(0.07, -dYaw * 0.55)) - this.sway.yaw) * follow - dYaw * 0.12;
    this.sway.pitch += (Math.max(-0.06, Math.min(0.06, -dPitch * 0.5)) - this.sway.pitch) * follow - dPitch * 0.1;
    this.sway.yaw = Math.max(-0.09, Math.min(0.09, this.sway.yaw));
    this.sway.pitch = Math.max(-0.08, Math.min(0.08, this.sway.pitch));

    const { velocity } = this.parts.player.controller.motion;
    const speed = Math.hypot(velocity.x, velocity.z);
    const moving = Math.min(1, speed / 8) * (Math.abs(velocity.y) < 0.5 ? 1 : 0.25);
    this.bobAmount += (moving - this.bobAmount) * (1 - Math.exp(-delta * 8));
    this.bobPhase += delta * (4 + speed * 1.15);
    const bobX = Math.cos(this.bobPhase) * 0.006 * this.bobAmount;
    const bobY = -Math.abs(Math.sin(this.bobPhase)) * 0.008 * this.bobAmount;
    const fall = Math.max(-0.02, Math.min(0.02, -velocity.y * 0.002));

    const pose = POSES[id];
    const drawDrop = this.drawAnim * this.drawAnim * 0.22;
    const reloadPitch = id === 'powerline-880' ? -0.06 * this.reloadTilt : 0.18 * this.reloadTilt;
    const reloadRoll = id === 'powerline-880' ? -0.34 * this.reloadTilt : -0.22 * this.reloadTilt;
    const kickZ = id === 'huerfano-45' ? 0 : -this.recoilKick;
    const kickRot = id === 'huerfano-45' ? 0 : -this.recoilPitch;

    anchor.position.set(
      pose.pos[0] + bobX + this.sway.yaw * 0.045,
      pose.pos[1] + bobY + fall - this.sway.pitch * 0.035 - drawDrop,
      pose.pos[2] + kickZ,
    );
    anchor.rotation.set(
      pose.rot[0] + this.sway.pitch * 0.85 + kickRot + reloadPitch + this.drawAnim * 0.55,
      pose.rot[1] + this.sway.yaw * 0.85,
      pose.rot[2] - this.sway.yaw * 0.55 + bobX * 1.2 + reloadRoll,
    );

    // Animate weapon-specific Blender parts!
    this.animateActiveWeapon(id, delta);

    if (this.flash && this.flashLeft > 0 && (this.flashLeft -= delta) <= 0) this.flash.isVisible = false;
    for (const shell of this.shells) {
      if (shell.left <= 0) continue;
      shell.left -= delta;
      shell.velocity.y -= 7.5 * delta;
      shell.mesh.position.addInPlace(shell.velocity.scale(delta));
      shell.mesh.rotation.addInPlace(shell.spin.scale(delta));
      if (shell.left <= 0) shell.mesh.isVisible = false;
    }
  }

  dispose(): void {
    for (const unsubscribe of this.unsubscribe.splice(0)) unsubscribe();
    this.anchor?.dispose(false, true);
    this.anchor = null;
  }

  private setHolderVisible(holder: TransformNode | null, visible: boolean): void {
    if (!holder) return;
    holder.setEnabled(visible);
    for (const mesh of holder.getChildMeshes(false)) {
      mesh.isVisible = visible;
      mesh.alwaysSelectAsActiveMesh = visible;
    }
  }

  private selectView(id: WeaponId): void {
    this.activeId = id;
    const isHuerfano = id === 'huerfano-45';
    this.setHolderVisible(this.huerfanoHolder, isHuerfano);
    this.setHolderVisible(this.handsHolder, !isHuerfano);

    for (const [wid, rig] of this.weaponRigs) {
      this.setHolderVisible(rig.holder, wid === id);
    }

    if (isHuerfano) {
      this.playHuerfano('Hands_Draw');
      if (this.flash && this.huerfanoHolder) {
        const muzzle = this.huerfanoHolder.getChildTransformNodes().find((n) => n.name === 'socket_muzzle') ?? this.huerfanoHolder;
        this.flash.parent = muzzle;
      }
    } else {
      this.drawAnim = 1.0;
      const pose = POSES[id];
      if (this.handsHolder && pose.handPos && pose.handRot) {
        this.handsHolder.position.set(pose.handPos[0], pose.handPos[1], pose.handPos[2]);
        this.handsHolder.rotation.set(pose.handRot[0], pose.handRot[1], pose.handRot[2]);
      }
      const rig = this.weaponRigs.get(id);
      if (this.flash && rig) {
        this.flash.parent = rig.muzzle;
      }
    }
  }

  private animateActiveWeapon(id: WeaponId, delta: number): void {
    const rig = this.weaponRigs.get(id);
    if (!rig) return;
    const snap = this.arsenal.snapshot();

    if (id === 'powerline-880') {
      const p = snap.powerline;
      // 1) Front-hinged under-barrel pump lever swings down 68° and snaps back on every pump!
      const pumpNode = rig.parts.get('pump_arm');
      if (pumpNode) {
        const swing = Math.sin(p.pumpSwing * Math.PI) * 1.18; // ~68 deg swing down
        pumpNode.rotationQuaternion = null;
        pumpNode.rotation.set(swing, 0, 0);
      }
      // 2) Live analog pressure gauge needle smoothly sweeps 0 -> 10 pumps across the painted dial!
      this.gaugeSmoothed += (p.pumps - this.gaugeSmoothed) * Math.min(1, delta * 14);
      const needle = rig.parts.get('gauge_needle');
      if (needle) {
        // 0 pumps = -135 deg, 5 pumps = 0 deg (up), 10 pumps = +135 deg (red overpressure zone!)
        const angle = ((this.gaugeSmoothed - 5) / 5) * (Math.PI * 0.72);
        needle.rotationQuaternion = null;
        needle.rotation.set(0, 0, -angle);
      }
      // 3) Reciprocating brass-knobbed bolt + visible lead diabolo pellet during the 5.0 s load!
      const bolt = rig.parts.get('bolt');
      const boltBase = rig.basePos.get('bolt');
      if (bolt && boltBase) {
        const open = p.loading ? Math.sin(Math.min(1, p.loadProgress * 1.15) * Math.PI) : 0;
        bolt.position.set(boltBase.x, boltBase.y, boltBase.z - open * 0.052);
        bolt.rotationQuaternion = null;
        bolt.rotation.set(0, 0, open * 0.75);
      }
      const pellet = rig.parts.get('pellet');
      const pelletBase = rig.basePos.get('pellet');
      if (pellet && pelletBase) {
        const show = p.loading && p.loadProgress > 0.25 && p.loadProgress < 0.85;
        pellet.setEnabled(show);
        if (show) {
          const drop = Math.max(0, 1 - (p.loadProgress - 0.25) / 0.35);
          pellet.position.set(pelletBase.x, pelletBase.y + drop * 0.032, pelletBase.z);
        }
      }
      // Subtle gun cant & left-hand dip when pumping so the hinged pump lever feels weighty and tactile
      if (p.pumpSwing > 0.01 && this.anchor) {
        const s = Math.sin(p.pumpSwing * Math.PI);
        this.anchor.rotation.z += s * 0.22;
        this.anchor.rotation.x -= s * 0.08;
        if (this.handsHolder && POSES['powerline-880'].handPos) {
          const hp = POSES['powerline-880'].handPos;
          this.handsHolder.position.set(hp[0], hp[1] - s * 0.045, hp[2] + s * 0.03);
        }
      } else if (this.handsHolder && POSES['powerline-880'].handPos) {
        const hp = POSES['powerline-880'].handPos;
        this.handsHolder.position.set(hp[0], hp[1], hp[2]);
      }
    } else if (id === 'trinchera-nailer') {
      const bolt = rig.parts.get('bolt');
      const base = rig.basePos.get('bolt');
      if (bolt && base) bolt.position.set(base.x, base.y, base.z - this.boltKick * 0.035);
    } else if (id === 'la-veta-lamp') {
      const rotor = rig.parts.get('rotor');
      if (rotor) {
        rotor.rotationQuaternion = null;
        rotor.rotation.z += delta * (3.0 + snap.lampHeat * 28);
      }
    } else if (id === 'spanish-peaks-twins') {
      const bl = rig.parts.get('barrel_l');
      const br = rig.parts.get('barrel_r');
      const rate = 1.5 + snap.twinsSpin * 34;
      if (bl) { bl.rotationQuaternion = null; bl.rotation.z += delta * rate; }
      if (br) { br.rotationQuaternion = null; br.rotation.z -= delta * rate; }
    } else if (id === 'raton-thumper') {
      this.drumAngle += (this.drumTarget - this.drumAngle) * Math.min(1, delta * 12);
      const drum = rig.parts.get('drum');
      if (drum) { drum.rotationQuaternion = null; drum.rotation.z = this.drumAngle; }
    } else if (id === 'ring-auger') {
      const ring = rig.parts.get('ring');
      if (ring) {
        ring.setEnabled(this.ringHideLeft <= 0);
        ring.rotationQuaternion = null;
        ring.rotation.y += delta * 18;
      }
    } else if (id === 'kuiper-lance') {
      const lens = rig.parts.get('lens');
      if (lens) {
        lens.rotationQuaternion = null;
        lens.rotation.z += delta * (snap.cryoActive ? 22 : 2.5);
      }
    } else if (id === 'vector-state-ray') {
      const ga = rig.parts.get('gyro_a');
      const gb = rig.parts.get('gyro_b');
      const core = rig.parts.get('core');
      const boost = snap.vectorActive ? 14 : 1;
      if (ga) { ga.rotationQuaternion = null; ga.rotation.z += delta * 1.8 * boost; ga.rotation.x += delta * 0.9 * boost; }
      if (gb) { gb.rotationQuaternion = null; gb.rotation.y -= delta * 2.4 * boost; gb.rotation.z -= delta * 1.1 * boost; }
      if (core) {
        core.rotationQuaternion = null;
        core.rotation.y += delta * 2.0 * boost;
        const s = 1 + Math.sin(this.time * (snap.vectorActive ? 28 : 5)) * (snap.vectorActive ? 0.35 : 0.08);
        core.scaling.setAll(s);
      }
    }
  }

  private playHuerfano(name: string, loop = false): void {
    const next = this.huerfanoClips.get(name);
    if (!next) return;
    this.huerfanoCurrent?.stop();
    next.start(loop, 1, next.from, next.to, false);
    this.huerfanoCurrent = next;
    const fps = next.targetedAnimations[0]?.animation.framePerSecond ?? 60;
    this.huerfanoOneShot = loop ? 0 : Math.max(0.05, (next.to - next.from) / fps - 0.02);
  }

  private onFired(): void {
    const id = this.activeId;
    if (id === 'powerline-880') return; // handled by arsenal.events.onPowerlineFire only when shot actually fires

    if (id === 'huerfano-45') {
      this.playHuerfano('Hands_Fire');
      this.parts.audio.play(SOUNDS.shotBody);
      this.ejectShell();
    } else if (id === 'cucharas-stoper') {
      this.recoilKick = 0.095;
      this.recoilPitch = 0.22;
      const rig = this.weaponRigs.get('cucharas-stoper');
      rig?.clips.get('S12_Trigger')?.start(false, 1);
      this.cues.push({ at: 0.14, sound: SOUNDS.stoperPump });
      this.ejectShell();
    } else {
      this.recoilKick = id === 'spanish-peaks-twins' || id === 'trinchera-nailer' ? 0.022 : 0.035;
      this.recoilPitch = id === 'spanish-peaks-twins' || id === 'trinchera-nailer' ? 0.03 : 0.06;
    }

    const pose = POSES[id];
    this.triggerFlash(pose.flashColor ?? '#ffd9a0', pose.flashScale ?? 1.0);
  }

  private onReloadStarted(): void {
    if (this.activeId === 'huerfano-45') {
      this.playHuerfano('Hands_Reload');
      this.cues = [{ at: 0.4, sound: SOUNDS.magOut }, { at: 1.2, sound: SOUNDS.magIn }];
    } else if (this.activeId === 'cucharas-stoper') {
      this.weaponRigs.get('cucharas-stoper')?.clips.get('S12_Pump')?.start(false, 1);
    }
  }

  private triggerFlash(hex: string, scaleMul: number): void {
    if (!this.flash || !this.flashMat) return;
    this.flashMat.emissiveColor = Color3.FromHexString(hex);
    this.flash.isVisible = true;
    this.flash.rotation.z = Math.random() * Math.PI * 2;
    const size = (0.75 + Math.random() * 0.5) * scaleMul;
    this.flash.scaling.set(size, size, size);
    this.flashLeft = 0.048;
  }

  private ejectShell(): void {
    const shell = this.shells[this.nextShell++ % this.shells.length];
    if (!shell) return;
    shell.mesh.position.set(0.02, 0.046, 0.016);
    shell.mesh.isVisible = true;
    shell.velocity.set(0.9 + Math.random() * 0.5, 1.0 + Math.random() * 0.4, -0.35 + Math.random() * 0.3);
    shell.spin.set(14 + Math.random() * 10, Math.random() * 8, 9 + Math.random() * 12);
    shell.left = 0.6;
    this.cues.push({ at: 0.42, sound: SOUNDS.shell });
  }

  private createFlash(parent: TransformNode): Mesh {
    const scene = this.parts.renderer.scene;
    const texture = new DynamicTexture('muzzle-flash', 128, scene, false);
    const ctx = texture.getContext() as unknown as CanvasRenderingContext2D;
    ctx.clearRect(0, 0, 128, 128);
    ctx.translate(64, 64);
    for (let i = 0; i < 7; i++) {
      ctx.rotate((Math.PI * 2) / 7 + i * 0.37);
      const reach = 34 + ((i * 53) % 26);
      const spike = ctx.createLinearGradient(0, 0, reach, 0);
      spike.addColorStop(0, 'rgba(255,255,255,0.95)');
      spike.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = spike;
      ctx.beginPath();
      ctx.moveTo(0, -7);
      ctx.lineTo(reach, 0);
      ctx.lineTo(0, 7);
      ctx.fill();
    }
    const core = ctx.createRadialGradient(0, 0, 0, 0, 0, 30);
    core.addColorStop(0, 'rgba(255,255,255,1)');
    core.addColorStop(0.5, 'rgba(255,255,255,0.7)');
    core.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(0, 0, 30, 0, Math.PI * 2);
    ctx.fill();
    texture.update();
    texture.hasAlpha = true;

    const material = new StandardMaterial('muzzle-flash', scene);
    material.emissiveTexture = texture;
    material.opacityTexture = texture;
    material.emissiveColor = Color3.FromHexString('#ffd9a0');
    material.diffuseColor = Color3.Black();
    material.specularColor = Color3.Black();
    material.disableLighting = true;
    material.alphaMode = Constants.ALPHA_ADD;
    material.backFaceCulling = false;
    material.fogEnabled = false;
    this.flashMat = material;

    const flash = CreatePlane('muzzle-flash', { size: 0.2 }, scene);
    flash.material = material;
    flash.parent = parent;
    flash.position.set(0, 0, 0.035);
    flash.billboardMode = 7;
    flash.renderingGroupId = VIEW_GROUP;
    flash.isPickable = false;
    flash.isVisible = false;
    flash.applyFog = false;
    return flash;
  }

  private createShells(parent: TransformNode): void {
    const scene = this.parts.renderer.scene;
    const brass = new StandardMaterial('shell-brass', scene);
    brass.diffuseColor = new Color3(0.72, 0.55, 0.24);
    brass.emissiveColor = new Color3(0.2, 0.14, 0.05);
    brass.specularColor = new Color3(0.9, 0.8, 0.5);
    brass.fogEnabled = false;
    for (let i = 0; i < 5; i++) {
      const mesh = CreateCylinder(`shell-${i}`, { height: 0.023, diameter: 0.0118, tessellation: 10 }, scene);
      mesh.material = brass;
      mesh.parent = parent;
      mesh.renderingGroupId = VIEW_GROUP;
      mesh.isPickable = false;
      mesh.isVisible = false;
      mesh.applyFog = false;
      this.shells.push({ mesh, velocity: new Vector3(), spin: new Vector3(), left: 0 });
    }
  }
}
