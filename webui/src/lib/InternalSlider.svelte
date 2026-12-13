<script>
  let { label, value, min = 0, max = 1, step = 0.01, format = (v) => v.toFixed(2), onchange } = $props();

  let dragging = $state(false);
  let draft = $state(value);

  $effect(() => {
    if (!dragging) draft = value;
  });

  function onInput(event) {
    dragging = true;
    draft = Number(event.currentTarget.value);
    onchange(draft);
  }

  function onRelease() {
    dragging = false;
  }
</script>

<label class="row internal-row">
  <span class="label">{label}</span>
  <input
    type="range"
    {min}
    {max}
    {step}
    value={draft}
    oninput={onInput}
    onpointerup={onRelease}
    onpointercancel={onRelease}
    onblur={onRelease}
  />
  <span class="value">{format(Number(draft))}</span>
</label>
