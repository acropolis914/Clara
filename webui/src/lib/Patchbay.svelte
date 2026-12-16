<script>
  import { SvelteFlow, Background, Controls, MiniMap } from '@xyflow/svelte';
  import Patchbox from './Patchbox.svelte';
  import Containerbox from './Containerbox.svelte';

  let {
    graph = { boxes: [], connections: [], containers: [] },
    onconnect,
    ondisconnect,
    onmove,
    oninternal
  } = $props();

  const nodeTypes = { patchbox: Patchbox, container: Containerbox };

  function buildNodes(data) {
    const containers = (data.containers || []).map((container) => ({
      id: container.id,
      type: 'container',
      position: { x: container.x, y: container.y },
      data: container,
      draggable: false,
      selectable: false,
      connectable: false,
      zIndex: 0
    }));
    const boxes = data.boxes.map((box) => ({
      id: box.id,
      type: 'patchbox',
      position: { x: box.x, y: box.y },
      data: { ...box, oninternal },
      zIndex: 1
    }));
    return [...containers, ...boxes];
  }

  function buildEdges(data) {
    return data.connections.map((conn) => ({
      id: `c${conn.id}`,
      source: conn.out,
      sourceHandle: String(conn.outp),
      target: conn.in,
      targetHandle: String(conn.inp),
      data: { id: conn.id }
    }));
  }

  let nodes = $state(buildNodes(graph));
  let edges = $state(buildEdges(graph));

  $effect(() => {
    const data = graph;
    const nextNodes = buildNodes(data);
    const nextEdges = buildEdges(data);
    nodes = nextNodes;
    edges = nextEdges;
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
      fitView
      fitViewOptions={{ padding: 0.1, maxZoom: 1 }}
      minZoom={0.1}
      maxZoom={2}
      snapToGrid
      snapGrid={[20, 20]}
      nodesConnectable
      deleteKey="Backspace"
    >
      <Background gap={20} size={1} />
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
</style>
