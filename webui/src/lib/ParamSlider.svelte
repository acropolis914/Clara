<script>
  let { param, onchange } = $props();

  let dragging = $state(false);
  let draft = $state(param.value);

  // Remote updates (another client, the plugin UI, automation) land while the
  // slider is idle; while dragging, the local draft wins so the thumb never jumps.
  $effect(() => {
    if (!dragging) draft = param.value;
  });

  const span = $derived(param.max - param.min);
  const step = $derived(
    param.step > 0 ? param.step : span > 200 ? span / 1000 : span > 20 ? 0.01 : 0.001
  );
  const decimals = $derived(span > 200 ? 0 : span > 20 ? 2 : 3);

  function onInput(event) {
    dragging = true;
    draft = Number(event.currentTarget.value);
    onchange(draft);
  }

  function onRelease() {
    dragging = false;
  }
</script>

<label class="row">
  <span class="label" title={param.name}>{param.name}</span>
  <input
    type="range"
    min={param.min}
    max={param.max}
    step={step}
    value={draft}
    oninput={onInput}
    onpointerup={onRelease}
    onpointercancel={onRelease}
    onblur={onRelease}
  />
  <span class="value">{Number(draft).toFixed(decimals)}</span>
</label>
