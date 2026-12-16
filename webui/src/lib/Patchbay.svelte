<script>
  import { untrack } from 'svelte';
  import { SvelteFlow, Controls, MiniMap } from '@xyflow/svelte';
  import Patchbox from './Patchbox.svelte';
  import Frames from './Frames.svelte';
  import Dots from './Dots.svelte';
  import FitOnce from './FitOnce.svelte';

  let {
    graph = { boxes: [], connections: [], containers: [] },
    fitSignal = 0,
    onconnect,
    ondisconnect,
    onmove,
    oninternal
  } = $props();

  const nodeTypes = { patchbox: Patchbox };

  let nodes = $state([]);
  let edges = $state([]);

  function syncNodes(data) {
    const current = untrack(() => nodes);
    const incoming = new Map(data.boxes.map((box) => [box.id, box]));

    for (const node of [...current]) {
      if (!incoming.has(node.id)) current.splice(current.indexOf(node), 1);
    }

    for (const box of data.boxes) {
      const node = current.find((n) => n.id === box.id);
      if (!node) {
        current.push({
          id: box.id,
          type: 'patchbox',
          position: { x: box.x, y: box.y },
          data: { ...box, oninternal },
          zIndex: 1
        });
        continue;
      }
      node.data = { ...box, oninternal };
      if (!node.dragging) {
        node.position.x = box.x;
        node.position.y = box.y;
      }
    }
  }

  function syncEdges(data) {
    edges = data.connections.map((conn) => ({
      id: `c${conn.id}`,
      source: conn.out,
      sourceHandle: String(conn.outp),
      target: conn.in,
      targetHandle: String(conn.inp),
      data: { id: conn.id }
    }));
  }

  $effect(() => {
    const data = graph;
    syncNodes(data);
    syncEdges(data);
  });

  function findPort(nodeId, handleId) {
    const box = graph.boxes.find((b) => b.id === nodeId);
    return box?.ports.find((p) => String(p.id) === handleId);
  }

  function isValidConnection(connection) {
    if (connection.source === connection.target) return false;
    const out = findPort(connection.source, connection.sourceHandle);
    const inc = findPort(connection.target, connection.targetHandle);
    return Boolean(out && inc && out.type === inc.type);
  }

  function handleConnect(connection) {
    const out = connection.source.split(':');
    const inc = connection.target.split(':');
    onconnect({
      out_group: Number(out[0]),
      out_port: Number(connection.sourceHandle),
      in_group: Number(inc[0]),
      in_port: Number(connection.targetHandle)
    });
  }

  function handleDelete({ edges: removed }) {
    for (const edge of removed) ondisconnect(edge.data.id);
  }
</script>

{#if graph.boxes.length === 0}
  <p class="empty">No patchbay nodes. Open a project in Clara.</p>
{:else}
  <div class="flow">
    <SvelteFlow
      bind:nodes
      bind:edges
      {nodeTypes}
      {isValidConnection}
      onconnect={(connection) => handleConnect(connection)}
      ondelete={handleDelete}
      onbeforedelete={({ edges: removable }) => ({ nodes: [], edges: removable })}
      onnodedragstop={({ node }) =>
        onmove({
          group: node.data.group,
          side: node.data.side,
          x: node.position.x,
          y: node.position.y
        })}
      minZoom={0.1}
      maxZoom={2}
      snapToGrid
      snapGrid={[20, 20]}
      nodesConnectable
      deleteKey="Backspace"
    >
      <Frames containers={graph.containers ?? []} />
      <FitOnce {fitSignal} />
      <Dots />
      <Controls />
      <MiniMap pannable zoomable />
    </SvelteFlow>
  </div>
{/if}

<style>
  .flow {
    flex: 1;
    min-height: 0;
    border: 1px solid var(--line);
    border-radius: 6px;
    overflow: hidden;
    background: var(--bg);
  }

  .flow :global(.svelte-flow) {
    background: #14161a;
  }

  .flow :global(.svelte-flow__edge-path) {
    stroke: #61806f;
    stroke-width: 2;
  }

  .flow :global(.svelte-flow__edge.selected .svelte-flow__edge-path) {
    stroke: var(--accent);
  }

  .flow :global(.svelte-flow__attribution) {
    background: transparent;
    color: #5b6270;
  }

  .flow :global(.svelte-flow__minimap) {
    width: 170px;
    height: 110px;
    background: #191c21;
    border: 1px solid var(--line);
    border-radius: 5px;
  }

  .flow :global(.svelte-flow__minimap-mask) {
    fill: rgb(23 25 29 / 70%);
  }

  @media (pointer: coarse) {
    .flow :global(.svelte-flow__controls) {
      box-shadow: 0 2px 10px rgb(0 0 0 / 45%);
    }

    .flow :global(.svelte-flow__controls-button) {
      width: 40px;
      height: 40px;
    }

    .flow :global(.svelte-flow__controls-button svg) {
      width: 18px;
      height: 18px;
    }

    .flow :global(.svelte-flow__minimap) {
      width: 150px;
      height: 100px;
    }
  }
</style>
