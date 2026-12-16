<script>
  import { useNodes, useSvelteFlow } from '@xyflow/svelte';

  let { fitSignal = 0 } = $props();

  const { fitView } = useSvelteFlow();
  const nodes = useNodes();

  // fitView on mount runs before the first snapshot fills the graph, and a
  // pane resize needs another fit, so refit whenever the signal changes.
  let last = -1;

  $effect(() => {
    const signal = fitSignal;
    if (nodes.current.length === 0 || signal === last) return;
    last = signal;
    // Nodes need a couple of frames to report their measured size.
    setTimeout(() => fitView({ padding: 0.08, minZoom: 0.4, maxZoom: 1 }), 120);
    setTimeout(() => fitView({ padding: 0.08, minZoom: 0.4, maxZoom: 1 }), 600);
  });
</script>
