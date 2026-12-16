<script>
  import { onMount } from 'svelte';
  import { io } from 'socket.io-client';
  import PluginCard from './lib/PluginCard.svelte';
  import Patchbay from './lib/Patchbay.svelte';

  const SERVER = import.meta.env.VITE_CLARA_WS || 'http://127.0.0.1:11111';
  const SPLIT_KEY = 'clara.split';
  const RATIO_KEY = 'clara.splitRatio';

  let status = $state('connecting');
  let plugins = $state([]);
  let cap = $state(96);
  let query = $state('');
  let activeOnly = $state(false);
  let view = $state('rack');
  let graph = $state({ boxes: [], connections: [], containers: [] });

  let split = $state(localStorage.getItem(SPLIT_KEY) === '1');
  let splitRatio = $state(Number(localStorage.getItem(RATIO_KEY)) || 0.5);
  let splitEl = $state(null);
  let fitSignal = $state(0);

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

  function setSplit(enabled) {
    split = enabled;
    localStorage.setItem(SPLIT_KEY, enabled ? '1' : '0');
    // Svelte Flow needs a resize tick when its container changes width.
    setTimeout(() => window.dispatchEvent(new Event('resize')), 60);
    fitSignal += 1;
  }

  function startSplitDrag(event) {
    if (!splitEl) return;
    event.preventDefault();
    const horizontal = getComputedStyle(splitEl).flexDirection === 'row';
    const move = (ev) => {
      const box = splitEl.getBoundingClientRect();
      const position = horizontal
        ? (ev.clientX - box.left) / box.width
        : (ev.clientY - box.top) / box.height;
      splitRatio = Math.min(0.8, Math.max(0.2, position));
      localStorage.setItem(RATIO_KEY, String(splitRatio));
    };
    const stop = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', stop);
      window.removeEventListener('pointercancel', stop);
      window.dispatchEvent(new Event('resize'));
      fitSignal += 1;
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', stop);
    window.addEventListener('pointercancel', stop);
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

{#snippet rackPane()}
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
{/snippet}

{#snippet patchbayPane()}
  <Patchbay
    {graph}
    {fitSignal}
    onconnect={sendConnect}
    ondisconnect={sendDisconnect}
    onmove={sendMove}
    oninternal={sendInternal}
  />
{/snippet}

<header>
  <h1>Clara</h1>
  <nav class="views">
    <button class:active={view === 'rack'} onclick={() => (view = 'rack')}>Rack</button>
    <button class:active={view === 'patchbay'} onclick={() => (view = 'patchbay')}>
      Patchbay
    </button>
  </nav>
  <label class="toggle split-toggle">
    <input type="checkbox" checked={split} onchange={(event) => setSplit(event.currentTarget.checked)} />
    Split
  </label>
  {#if view === 'rack' || split}
    <input class="search" type="search" placeholder="Search plugins and parameters" bind:value={query} />
    <label class="toggle">
      <input type="checkbox" bind:checked={activeOnly} />
      Active only
    </label>
  {:else}
    <span class="hint">Drag a cable from an output to an input · tap a cable to cut it</span>
  {/if}
  <span class="status" class:live={status === 'live'}>{status}</span>
  <span class="count">
    {#if split}
      {visible.length}/{plugins.length} plugins · {graph.boxes.length} nodes · {graph.connections.length} cables
    {:else if view === 'rack'}
      {visible.length}/{plugins.length} plugins · max {cap}
    {:else}
      {graph.boxes.length} nodes · {graph.connections.length} cables
    {/if}
  </span>
</header>

{#if split}
  <div class="split" bind:this={splitEl} style:--ratio={splitRatio}>
    <section class="pane">{@render rackPane()}</section>
    <div
      class="divider"
      role="separator"
      aria-label="Resize split"
      onpointerdown={startSplitDrag}
    ></div>
    <section class="pane flow-pane">{@render patchbayPane()}</section>
  </div>
{:else}
  <main class:flow-view={view === 'patchbay'}>
    {#if view === 'rack'}
      {@render rackPane()}
    {:else}
      {@render patchbayPane()}
    {/if}
  </main>
{/if}
