<script>
  import { onMount } from 'svelte';
  import { io } from 'socket.io-client';
  import PluginCard from './lib/PluginCard.svelte';

  const SERVER = import.meta.env.VITE_CLARA_WS || 'http://127.0.0.1:11111';

  let status = $state('connecting');
  let plugins = $state([]);
  let cap = $state(96);
  let query = $state('');
  let activeOnly = $state(false);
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
      const plugin = plugins.find((p) => p.id === change.plugin);
      if (!plugin) continue;
      plugin.internal = {
        volume: change.volume,
        drywet: change.drywet,
        active: change.active
      };
      plugin.active = change.active;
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

  onMount(() => {
    socket = io(SERVER, { transports: ['websocket', 'polling'] });
    socket.on('connect', () => {
      status = 'live';
      socket.emit('rack');
    });
    socket.on('disconnect', () => (status = 'offline'));
    socket.on('connect_error', () => (status = 'offline'));
    socket.on('rack', (data) => {
      plugins = data.plugins;
      cap = data.maxParams ?? cap;
    });
    socket.on('params', applyChanges);
    socket.on('internal', applyInternal);
    return () => socket.close();
  });
</script>

<header>
  <h1>Clara rack</h1>
  <input class="search" type="search" placeholder="Search plugins and parameters" bind:value={query} />
  <label class="toggle">
    <input type="checkbox" bind:checked={activeOnly} />
    Active only
  </label>
  <span class="status" class:live={status === 'live'}>{status}</span>
  <span class="count">{visible.length}/{plugins.length} plugins · max {cap}</span>
</header>

<main>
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
</main>
