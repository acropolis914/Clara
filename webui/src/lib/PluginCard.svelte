<script>
  import ParamSlider from './ParamSlider.svelte';
  import InternalSlider from './InternalSlider.svelte';

  let { plugin, query = '', onchange, oninternal } = $props();
  let open = $state(true);

  const internal = $derived(plugin.internal || { volume: 0, drywet: 1, active: true });
  const normalisedQuery = $derived((query || '').trim().toLowerCase());
  const matchesPlugin = $derived(
    normalisedQuery !== '' && plugin.name.toLowerCase().includes(normalisedQuery)
  );
  const params = $derived(
    normalisedQuery === '' || matchesPlugin
      ? plugin.params
      : plugin.params.filter((p) => p.name.toLowerCase().includes(normalisedQuery))
  );
  const hidden = $derived(normalisedQuery !== '' && !matchesPlugin && params.length === 0);
</script>

{#if !hidden}
  <section class="plugin" class:bypassed={!internal.active}>
    <div class="head" role="button" tabindex="0" onclick={() => (open = !open)} onkeydown={(e) => { if (e.key === 'Enter' || e.key === ' ') open = !open; }}>
      <span class="chev">{open ? '▾' : '▸'}</span>
      <span class="name">{plugin.name}</span>
      <span class="meta">{plugin.type} · {plugin.params.length}</span>
      <button
        class="power"
        class:on={internal.active}
        title={internal.active ? 'Click to bypass (power off)' : 'Click to enable'}
        onclick={(event) => {
          event.stopPropagation();
          oninternal('active', internal.active ? 0 : 1);
        }}
      >{internal.active ? 'on' : 'off'}</button>
    </div>

    {#if open}
      <div class="internal">
        <InternalSlider
          label="Volume"
          value={internal.volume}
          min={0}
          max={1.27}
          step={0.001}
          onchange={(v) => oninternal('volume', v)}
        />
        <InternalSlider
          label="Wet"
          value={internal.drywet}
          min={0}
          max={1}
          step={0.001}
          onchange={(v) => oninternal('drywet', v)}
        />
        <InternalSlider
          label="Bypass"
          value={1 - internal.drywet}
          min={0}
          max={1}
          step={0.001}
          onchange={(v) => oninternal('drywet', 1 - v)}
        />
      </div>

      <div class="params">
        {#each params as param (param.i)}
          <ParamSlider {param} onchange={(value) => onchange(param.i, value)} />
        {/each}
        {#if params.length === 0 && normalisedQuery !== ''}
          <p class="nomatch">No parameters match "{query}".</p>
        {/if}
      </div>
    {/if}
  </section>
{/if}
