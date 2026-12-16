<script>
  import { useNodes, ViewportPortal } from '@xyflow/svelte';

  let { containers = [] } = $props();

  const PAD_X = 14;
  const PAD_TOP = 30;
  const PAD_BOTTOM = 14;

  const nodes = useNodes();

  // Frames are laid out from the measured browser nodes, not the Qt canvas
  // rectangles, so they hug the cards at every zoom level.
  const frames = $derived.by(() => {
    const meta = new Map(containers.map((container) => [container.id, container]));
    const bounds = new Map();

    for (const node of nodes.current) {
      if (node.type !== 'patchbox') continue;
      const owner = node.data?.container;
      if (!owner) continue;
      const width = node.measured?.width ?? 0;
      const height = node.measured?.height ?? 0;
      if (!width || !height) continue;
      const box = bounds.get(owner) ?? {
        minX: Infinity,
        minY: Infinity,
        maxX: -Infinity,
        maxY: -Infinity
      };
      box.minX = Math.min(box.minX, node.position.x);
      box.minY = Math.min(box.minY, node.position.y);
      box.maxX = Math.max(box.maxX, node.position.x + width);
      box.maxY = Math.max(box.maxY, node.position.y + height);
      bounds.set(owner, box);
    }

    return [...bounds.entries()].map(([id, box]) => {
      const info = meta.get(id) ?? {};
      return {
        id,
        title: info.title || 'Group',
        color: info.color || '',
        x: box.minX - PAD_X,
        y: box.minY - PAD_TOP,
        w: box.maxX - box.minX + PAD_X * 2,
        h: box.maxY - box.minY + PAD_TOP + PAD_BOTTOM
      };
    });
  });
</script>

<ViewportPortal target="back">
  {#each frames as frame (frame.id)}
    <div
      class="frame"
      style:left={`${frame.x}px`}
      style:top={`${frame.y}px`}
      style:width={`${frame.w}px`}
      style:height={`${frame.h}px`}
      style:border-color={frame.color || 'var(--line)'}
      style:background={frame.color
        ? `color-mix(in srgb, ${frame.color} 12%, transparent)`
        : 'rgb(255 255 255 / 2%)'}
    >
      <span class="tag" style:color={frame.color || 'var(--muted)'}>{frame.title}</span>
    </div>
  {/each}
</ViewportPortal>

<style>
  .frame {
    position: absolute;
    border: 1px solid var(--line);
    border-radius: 8px;
    pointer-events: none;
  }

  .tag {
    position: absolute;
    top: -9px;
    left: 10px;
    padding: 0 6px;
    background: #14161a;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.02em;
    white-space: nowrap;
  }
</style>
