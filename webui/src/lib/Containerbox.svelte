<script>
  let { data } = $props();
</script>

<div
  class="frame"
  style:width={`${data.w}px`}
  style:height={`${data.h}px`}
  style:border-color={data.color || 'var(--line)'}
>
  <span class="tag" style:color={data.color || 'var(--muted)'}>{data.title}</span>
</div>

<style>
  .frame {
    border: 1px solid var(--line);
    border-radius: 8px;
    background: color-mix(in srgb, var(--surface) 35%, transparent);
    pointer-events: none;
  }

  .tag {
    display: inline-block;
    margin: -9px 0 0 10px;
    padding: 0 6px;
    background: #17191d;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.02em;
    white-space: nowrap;
  }
</style>
