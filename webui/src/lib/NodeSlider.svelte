<script>
  let { label, value, min = 0, max = 1, step = 0.001, onchange } = $props();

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

<label class="node-slider">
  <span>{label}</span>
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
  <b>{Number(draft).toFixed(2)}</b>
</label>

<style>
  .node-slider {
    display: grid;
    grid-template-columns: 26px 1fr 32px;
    align-items: center;
    gap: 5px;
    color: #8a93a3;
  }

  .node-slider b {
    text-align: right;
    font-weight: 400;
    font-variant-numeric: tabular-nums;
    font-size: 9px;
  }

  .node-slider input {
    width: 100%;
    height: 12px;
    margin: 0;
    accent-color: #7aa2f7;
  }

  @media (pointer: coarse) {
    .node-slider {
      grid-template-columns: 30px 1fr 36px;
      min-height: 34px;
    }

    .node-slider span {
      font-size: 12px;
    }

    .node-slider b {
      font-size: 11px;
    }

    .node-slider input {
      height: 30px;
      touch-action: pan-x;
    }

    .node-slider input::-webkit-slider-thumb {
      width: 24px;
      height: 24px;
    }
  }
</style>
