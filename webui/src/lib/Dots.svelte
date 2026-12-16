<script>
  import { Background, useViewport } from '@xyflow/svelte';

  const viewport = useViewport();
  // Background scales dots by zoom; divide it out so they keep one screen pixel.
  const dot = $derived(1 / (viewport.current?.zoom || 1));
</script>

<Background gap={20} size={dot} />
