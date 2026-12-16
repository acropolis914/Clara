<script>
  import { Handle, Position } from '@xyflow/svelte';
  import NodeSlider from './NodeSlider.svelte';

  let { data } = $props();

  const inputs = $derived(data.ports.filter((p) => p.mode === 1));
  const outputs = $derived(data.ports.filter((p) => p.mode !== 1));
  const internal = $derived(data.internal);
  const isPlugin = $derived(data.plugin >= 0 && internal);
  const typeClass = (type) =>
    type === 2 || type === 3 ? 'midi' : type === 4 ? 'param' : 'audio';

  function togglePower() {
    data.oninternal(data.plugin, 'active', internal.active ? 0 : 1);
  }

</script>

<div
  class="patchbox"
  class:bypassed={isPlugin && !internal.active}
  class:split={data.split}
  style:--node-tint={data.color || 'transparent'}
>
  <div class="title">
    <span class="name" title={data.name}>{data.name}</span>
    {#if isPlugin}
      <button
        class="power"
        class:on={internal.active}
        title={internal.active ? 'Click to bypass' : 'Click to enable'}
        onclick={togglePower}
      >
        {internal.active ? 'on' : 'off'}
      </button>
    {/if}
  </div>

  {#if isPlugin}
    <div class="controls">
      <NodeSlider
        label="Vol"
        value={internal.volume}
        min={0}
        max={1.27}
        step={0.001}
        onchange={(value) => data.oninternal(data.plugin, 'volume', value)}
      />
      <NodeSlider
        label="Wet"
        value={internal.drywet}
        min={0}
        max={1}
        step={0.001}
        onchange={(value) => data.oninternal(data.plugin, 'drywet', value)}
      />
    </div>
  {/if}

  <div class="ports">
    <div class="col">
      {#each inputs as port (port.id)}
        <div class="port in {typeClass(port.type)}">
          <Handle type="target" position={Position.Left} id={String(port.id)} />
          <span>{port.name}</span>
        </div>
      {/each}
    </div>
    <div class="col">
      {#each outputs as port (port.id)}
        <div class="port out {typeClass(port.type)}">
          <span>{port.name}</span>
          <Handle type="source" position={Position.Right} id={String(port.id)} />
        </div>
      {/each}
    </div>
  </div>
</div>

<style>
  .patchbox {
    width: 210px;
    border: 1px solid #3a414c;
    border-top: 2px solid var(--node-tint, #3a414c);
    border-radius: 5px;
    background: #1f2228;
    color: #dfe3ea;
    font-size: 11px;
    box-shadow: 0 2px 10px rgb(0 0 0 / 35%);
  }

  .patchbox.bypassed {
    opacity: 0.55;
  }

  .title {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 5px 8px;
    font-weight: 600;
    font-size: 12px;
    border-bottom: 1px solid #2e333c;
  }

  .name {
    flex: 1;
    min-width: 0;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .power {
    flex: none;
    border: 1px solid #3a414c;
    border-radius: 3px;
    padding: 0 5px;
    background: transparent;
    color: #8a93a3;
    font: inherit;
    font-size: 9px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    cursor: pointer;
  }

  .power.on {
    color: #7ee787;
    border-color: #2d4436;
  }

  .power:hover {
    border-color: var(--accent);
    color: #dfe3ea;
  }

  .controls {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 3px 8px 4px;
    border-bottom: 1px solid #2e333c;
    background: #1b1e23;
  }

  .ports {
    display: flex;
    gap: 4px;
    padding: 4px 0 5px;
  }

  .col {
    flex: 1 1 50%;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 1px;
  }

  .port {
    position: relative;
    display: flex;
    align-items: center;
    gap: 4px;
    min-height: 16px;
    padding: 0 8px;
    color: #8a93a3;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .port.out {
    justify-content: flex-end;
  }

  .port.audio {
    color: #9db8d8;
  }

  .port.midi {
    color: #d8b37a;
  }

  .port.param {
    color: #b79bd8;
  }

  .port :global(.svelte-flow__handle) {
    width: 7px;
    height: 7px;
    background: #5c9b6e;
    border: 1px solid #17191d;
  }

  .port.audio :global(.svelte-flow__handle) {
    background: #7aa2f7;
  }

  .port.midi :global(.svelte-flow__handle) {
    background: #e0af68;
  }

  .port.param :global(.svelte-flow__handle) {
    background: #bb9af7;
  }

  .port.in :global(.svelte-flow__handle) {
    left: -5px;
  }

  .port.out :global(.svelte-flow__handle) {
    right: -5px;
  }

  @media (pointer: coarse) {
    .patchbox {
      width: 240px;
      font-size: 13px;
    }

    .title {
      padding: 8px 10px;
      font-size: 14px;
    }

    .power {
      min-width: 44px;
      min-height: 28px;
      font-size: 11px;
      padding: 0 8px;
    }

    .controls {
      padding: 4px 10px 6px;
      gap: 2px;
    }

    .port {
      min-height: 28px;
      font-size: 12px;
      padding: 0 12px;
    }

    .port :global(.svelte-flow__handle) {
      width: 14px;
      height: 14px;
      border-width: 2px;
    }

    .port.in :global(.svelte-flow__handle) {
      left: -8px;
    }

    .port.out :global(.svelte-flow__handle) {
      right: -8px;
    }
  }
</style>
