<script>
  import { onMount } from 'svelte';
  import { io } from 'socket.io-client';
  import PluginCard from './lib/PluginCard.svelte';

  const SERVER = import.meta.env.VITE_CLARA_WS || 'http://127.0.0.1:8765';

  let status = $state('connecting');
  let plugins = $state([]);
  let cap = $state(96);
  let socket = null;
  let lastSent = new Map();

  function indexPlugins() {
    const map = new Map();
    for (const plugin of plugins) {
      for (const param of plugin.params) {
        map.set(`${plugin.id}:${param.i}`, param);
      }
    }
    return map;
  }

  function applyChanges(changes) {
    const map = indexPlugins();
    for (const change of changes) {
      const param = map.get(`${change.plugin}:${change.param}`);
      if (param) param.value = change.value;
    }
  }

  function sendParam(pluginId, paramId, value) {
    const key = `${pluginId}:${paramId}`;
    const now = performance.now();
    if (now - (lastSent.get(key) || 0) < 30) return;
    lastSent.set(key, now);
    socket?.emit('set', { plugin: pluginId, param: paramId, value });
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
    return () => socket.close();
  });
</script>

<header>
  <h1>Clara rack</h1>
  <span class="status" class:live={status === 'live'}>{status}</span>
  <span class="count">{plugins.length} plugins · max {cap} params each</span>
</header>

<main>
  {#if plugins.length === 0}
    <p class="empty">No plugins reported. Load a project in Clara.</p>
  {/if}
  {#each plugins as plugin (plugin.id)}
    <PluginCard {plugin} onchange={(paramId, value) => sendParam(plugin.id, paramId, value)} />
  {/each}
</main>
