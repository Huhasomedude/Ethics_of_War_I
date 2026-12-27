/**
 * Model loading for Ethics of War.
 *
 * Loads all Blender-authored .glb models from /models in parallel via Babylon's
 * glTF loader. Every weapon (slots 1–0), the standalone Silicon Carbide chassis
 * hands rig, and the game-LOD Hollowed Townie are bundled into the single build.
 */
import '@babylonjs/loaders/glTF/2.0';
import { LoadAssetContainerAsync } from '@babylonjs/core/Loading/sceneLoader';
import type { AssetContainer } from '@babylonjs/core/assetContainer';
import type { Scene } from '@babylonjs/core/scene';

import viewmodelUrl from '../../models/fp_huerfano45.glb?url';
import handsUrl from '../../models/fp_hands.glb?url';
import townieUrl from '../../models/hollowed_townie.glb?url';
import stoperUrl from '../../models/cucharas_stoper.glb?url';
import powerlineUrl from '../../models/powerline_880.glb?url';
import nailerUrl from '../../models/trinchera_nailer.glb?url';
import lampUrl from '../../models/la_veta_lamp.glb?url';
import twinsUrl from '../../models/spanish_peaks_twins.glb?url';
import thumperUrl from '../../models/raton_thumper.glb?url';
import augerUrl from '../../models/ring_auger.glb?url';
import kuiperUrl from '../../models/kuiper_lance.glb?url';
import vectorUrl from '../../models/vector_state_ray.glb?url';

export type WeaponId =
  | 'huerfano-45'
  | 'cucharas-stoper'
  | 'powerline-880'
  | 'trinchera-nailer'
  | 'la-veta-lamp'
  | 'spanish-peaks-twins'
  | 'raton-thumper'
  | 'ring-auger'
  | 'kuiper-lance'
  | 'vector-state-ray';

export interface GameAssets {
  /** Combined Silicon Carbide hands + Huerfano .45, clips Hands_*. */
  readonly viewmodel: AssetContainer;
  /** Standalone Silicon Carbide chassis hands rig (used with weapons 2–0 and VR). */
  readonly hands: AssetContainer;
  /** Hollowed Townie (game-LOD 3 merged skinned meshes, 25 bones, 8 clips). */
  readonly townie: AssetContainer;
  /** Weapon models for slots 2–0 (slot 1 is already inside `viewmodel`). */
  readonly weapons: Readonly<Record<Exclude<WeaponId, 'huerfano-45'>, AssetContainer>>;
}

async function loadContainer(scene: Scene, url: string, fileName: string): Promise<AssetContainer> {
  const blob = await (await fetch(url)).blob();
  const container = await LoadAssetContainerAsync(new File([blob], fileName), scene, { pluginExtension: '.glb' });
  for (const group of container.animationGroups) group.stop();
  return container;
}

export async function loadAssets(scene: Scene, report: (label: string) => void = () => {}): Promise<GameAssets> {
  report('Loading Silicon Carbide chassis hands, Townies & full 10-weapon arsenal');
  const [
    viewmodel,
    hands,
    townie,
    stoper,
    powerline,
    nailer,
    lamp,
    twins,
    thumper,
    auger,
    kuiper,
    vector,
  ] = await Promise.all([
    loadContainer(scene, viewmodelUrl, 'fp_huerfano45.glb'),
    loadContainer(scene, handsUrl, 'fp_hands.glb'),
    loadContainer(scene, townieUrl, 'hollowed_townie.glb'),
    loadContainer(scene, stoperUrl, 'cucharas_stoper.glb'),
    loadContainer(scene, powerlineUrl, 'powerline_880.glb'),
    loadContainer(scene, nailerUrl, 'trinchera_nailer.glb'),
    loadContainer(scene, lampUrl, 'la_veta_lamp.glb'),
    loadContainer(scene, twinsUrl, 'spanish_peaks_twins.glb'),
    loadContainer(scene, thumperUrl, 'raton_thumper.glb'),
    loadContainer(scene, augerUrl, 'ring_auger.glb'),
    loadContainer(scene, kuiperUrl, 'kuiper_lance.glb'),
    loadContainer(scene, vectorUrl, 'vector_state_ray.glb'),
  ]);

  return {
    viewmodel,
    hands,
    townie,
    weapons: {
      'cucharas-stoper': stoper,
      'powerline-880': powerline,
      'trinchera-nailer': nailer,
      'la-veta-lamp': lamp,
      'spanish-peaks-twins': twins,
      'raton-thumper': thumper,
      'ring-auger': auger,
      'kuiper-lance': kuiper,
      'vector-state-ray': vector,
    },
  };
}
