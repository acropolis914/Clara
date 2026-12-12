<script>
  import ParamSlider from './ParamSlider.svelte';

  let { plugin, onchange } = $props();
  let open = $state(true);
</script>

<section class="plugin">
  <button class="head" onclick={() => (open = !open)}>
    <span class="chev">{open ? '▾' : '▸'}</span>
    <span class="name">{plugin.name}</span>
    <span class="meta">{plugin.type} · {plugin.params.length}</span>
  </button>

  {#if open}
    <div class="params">
      {#each plugin.params as param (param.i)}
        <ParamSlider {param} onchange={(value) => onchange(param.i, value)} />
      {/each}
    </div>
  {/if}
</section>
