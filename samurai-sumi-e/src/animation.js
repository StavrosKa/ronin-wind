// AnimationMixer over the GLB's Blender actions, with cross-fades between clips.
import * as THREE from 'three';

export const CLIPS = [
  { name: 'Idle', label: 'Stillness' },
  { name: 'Walk', label: 'Walk' },
  { name: 'Draw', label: 'Draw' },
  { name: 'Wind', label: 'Wind' },
];

export function createAnimation(root, clips) {
  const mixer = new THREE.AnimationMixer(root);
  const actions = {};
  for (const clip of clips) actions[clip.name] = mixer.clipAction(clip);
  let current = null;
  function play(name, fade = 0.45) {
    const next = actions[name];
    if (!next || next === current) return;
    next.reset().setEffectiveWeight(1).setLoop(THREE.LoopRepeat, Infinity).play();
    if (current) current.crossFadeTo(next, fade, true);
    current = next;
  }
  return {
    mixer, actions, play,
    get current() { return current && current.getClip().name; },
    update(dt) { mixer.update(dt); },
  };
}
