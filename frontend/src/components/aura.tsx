"use client";

import { useEffect, useRef } from "react";
import styles from "./aura.module.css";

type Rgb = [number, number, number];

interface Blob {
  color: Rgb;
  x: number;
  y: number;
  radius: number;
  driftX: number;
  driftY: number;
  phase: number;
}

const blobs: Blob[] = [
  { color: [242, 169, 192], x: 0.22, y: 0.42, radius: 0.46, driftX: 0.11, driftY: 0.08, phase: 0 },
  { color: [247, 198, 160], x: 0.62, y: 0.28, radius: 0.42, driftX: 0.07, driftY: 0.12, phase: 1.7 },
  { color: [168, 220, 205], x: 0.08, y: 0.18, radius: 0.36, driftX: 0.09, driftY: 0.06, phase: 3.1 },
  { color: [199, 183, 234], x: 0.82, y: 0.62, radius: 0.44, driftX: 0.08, driftY: 0.1, phase: 4.4 },
  { color: [243, 217, 154], x: 0.46, y: 0.7, radius: 0.34, driftX: 0.12, driftY: 0.07, phase: 2.3 },
];

/** Render at a fraction of CSS size; the browser scales and blurs it on the GPU. */
const RESOLUTION = 0.22;
const FRAME_MS = 1000 / 30;

interface AuraProps {
  className?: string;
  /** 0 = calm drift, 1 = livelier and brighter (e.g. while the companion is replying). */
  energy?: number;
}

/**
 * Slowly drifting pastel aurora with a painterly streak texture.
 * Pauses offscreen and when the tab is hidden; renders one still frame under reduced motion.
 */
export function Aura({ className, energy = 0 }: AuraProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const energyRef = useRef(energy);

  useEffect(() => {
    energyRef.current = energy;
  }, [energy]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    let last = 0;
    let visible = true;
    let level = energyRef.current;
    const start = performance.now();

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      canvas.width = Math.max(1, Math.round(rect.width * RESOLUTION));
      canvas.height = Math.max(1, Math.round(rect.height * RESOLUTION));
    };

    const draw = (now: number) => {
      level += (energyRef.current - level) * 0.04;
      const t = ((now - start) / 1000) * (0.22 + level * 0.5);
      const { width, height } = canvas;
      const span = Math.max(width, height);
      context.clearRect(0, 0, width, height);
      for (const blob of blobs) {
        const x = (blob.x + Math.sin(t * blob.driftX * 6 + blob.phase) * 0.14) * width;
        const y = (blob.y + Math.cos(t * blob.driftY * 6 + blob.phase) * 0.12) * height;
        const radius = blob.radius * span * (1 + Math.sin(t * 0.9 + blob.phase) * 0.08 + level * 0.12);
        const gradient = context.createRadialGradient(x, y, 0, x, y, radius);
        const [r, g, b] = blob.color;
        gradient.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${0.78 + level * 0.15})`);
        gradient.addColorStop(0.55, `rgba(${r}, ${g}, ${b}, 0.32)`);
        gradient.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0)`);
        context.fillStyle = gradient;
        context.fillRect(0, 0, width, height);
      }
    };

    const loop = (now: number) => {
      frame = requestAnimationFrame(loop);
      if (!visible || document.hidden || now - last < FRAME_MS) return;
      last = now;
      draw(now);
    };

    resize();
    draw(performance.now());
    if (!reduced) frame = requestAnimationFrame(loop);

    const resizeObserver = new ResizeObserver(() => {
      resize();
      draw(performance.now());
    });
    resizeObserver.observe(canvas);
    const intersection = new IntersectionObserver(([entry]) => {
      visible = entry?.isIntersecting ?? true;
    });
    intersection.observe(canvas);

    return () => {
      cancelAnimationFrame(frame);
      resizeObserver.disconnect();
      intersection.disconnect();
    };
  }, []);

  return (
    <div className={`${styles.aura} ${className ?? ""}`} aria-hidden="true">
      <canvas ref={canvasRef} className={styles.canvas} />
      <div className={styles.streaks} />
    </div>
  );
}
