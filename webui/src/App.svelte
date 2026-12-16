<script>
  import { onMount } from 'svelte';
  import { io } from 'socket.io-client';
  import PluginCard from './lib/PluginCard.svelte';
  import Patchbay from './lib/Patchbay.svelte';

  const SERVER = import.meta.env.VITE_CLARA_WS || 'http://127.0.0.1:11111';

  let status = $state('connecting');
  let plugins = $state([]);
  let cap = $state(96);
  let query = $state('');
  let activeOnly = $state(false);
  let view = $state('rack');
  let graph = $state({ boxes: [], connections: [], containers: [] });
  let socket = null;
  let lastSent = new Map();

  const visible = $derived(activeOnly ? plugins.filter((p) => p.internal?.active) : plugins);

  function findParam(pluginId, paramId) {
    const plugin = plugins.find((p) => p.id === pluginId);
    return plugin?.params.find((p) => p.i === paramId);
  }

  function applyChanges(changes) {
    for (const change of changes) {
      const param = findParam(change.plugin, change.param);
      if (param) param.value = change.value;
    }
  }

  function applyInternal(changes) {
    for (const change of changes) {
      const internal = {
        volume: change.volume,
        drywet: change.drywet,
        active: change.active
      };
      const plugin = plugins.find((p) => p.id === change.plugin);
      if (plugin) {
        plugin.internal = internal;
        plugin.active = change.active;
      }
      for (const box of graph.boxes) {
        if (box.plugin === change.plugin) box.internal = internal;
      }
    }
  }

  function throttled(key, fn) {
    const now = performance.now();
    if (now - (lastSent.get(key) || 0) < 30) return;
    lastSent.set(key, now);
    fn();
  }

  function sendParam(pluginId, paramId, value) {
    throttled(`p${pluginId}:${paramId}`, () =>
      socket?.emit('set', { plugin: pluginId, param: paramId, value })
    );
  }

  function sendInternal(pluginId, key, value) {
    throttled(`i${pluginId}:${key}`, () =>
      socket?.emit('internal', { plugin: pluginId, key, value })
    );
  }

  function sendConnect(link) {
    socket?.emit('patchbay_connect', link);
  }

  function sendDisconnect(connectionId) {
    socket?.emit('patchbay_disconnect', { connection: connectionId });
  }

  function sendMove(move) {
    socket?.emit('patchbay_move', move);
  }

  onMount(() => {
    socket = io(SERVER, { transports: ['websocket', 'polling'] });
    socket.on('connect', () => {
      status = 'live';
      socket.emit('rack');
      socket.emit('patchbay');
    });
    socket.on('disconnect', () => (status = 'offline'));
    socket.on('connect_error', () => (status = 'offline'));
    socket.on('rack', (data) => {
      plugins = data.plugins;
      cap = data.maxParams ?? cap;
    });
    socket.on('params', applyChanges);
    socket.on('internal', applyInternal);
    socket.on('patchbay', (data) => (graph = { containers: [], ...data }));
    return () => socket.close();
  });
</script>

<header>
  <h1>Clara</h1>
  <nav class="views">
    <button class:active={view === 'rack'} onclick={() => (view = 'rack')}>Rack</button>
    <button class:active={view === 'patchbay'} onclick={() => (view = 'patchbay')}>
      Patchbay
    </button>
  </nav>
  {#if view === 'rack'}
    <input class="search" type="search" placeholder="Search plugins and parameters" bind:value={query} />
    <label class="toggle">
      <input type="checkbox" bind:checked={activeOnly} />
      Active only
    </label>
  {:else}
    <span class="hint">Drag a cable from an output to an input · select a cable and press Backspace to cut it</span>
  {/if}
  <span class="status" class:live={status === 'live'}>{status}</span>
  <span class="count">
    {#if view === 'rack'}
      {visible.length}/{plugins.length} plugins · max {cap}
    {:else}
      {graph.boxes.length} nodes · {graph.connections.length} cables
    {/if}
  </span>
</header>

<main class:flow-view={view === 'patchbay'}>
  {#if view === 'rack'}
    {#if plugins.length === 0}
      <p class="empty">No plugins reported. Load a project in Clara.</p>
    {/if}
    {#each visible as plugin (plugin.id)}
      <PluginCard
        {plugin}
        {query}
        onchange={(paramId, value) => sendParam(plugin.id, paramId, value)}
        oninternal={(key, value) => sendInternal(plugin.id, key, value)}
      />
    {/each}
  {:else}
    <Patchbay
      {graph}
      onconnect={sendConnect}
      ondisconnect={sendDisconnect}
      onmove={sendMove}
      oninternal={sendInternal}
    />
  {/if}
</main>
