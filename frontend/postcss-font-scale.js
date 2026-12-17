// 모든 글자를 한 번에 키운다 (사용자 요청 2026-12-16: 예전 앱 3001 만큼 — 메뉴 16px, 표 15.5px).
// 화면 코드의 text-[13px]·text-sm 은 main(mmfg-erp)과 같은 값으로 두고, 빌드할 때 CSS 의 font-size 만 바꾼다.
// 되돌리려면 postcss.config.js 에서 fontScale() 을 빼면 된다. 바꾸지 않을 곳은 값 뒤에 /* 그대로 */ 주석을 단다.
const grow = (px) => Math.round((px < 16 ? Math.max(px + 2.5, 14) : px * 1.2) * 2) / 2
const toPx = (v) => {
  const m = /^([\d.]+)(px|rem)$/.exec(v.trim())
  return m ? Number(m[1]) * (m[2] === 'rem' ? 16 : 1) : null
}

const plugin = () => ({
  postcssPlugin: 'font-scale',
  OnceExit(root) {
    root.walkDecls('font-size', (d) => {
      const next = d.next()
      if (next?.type === 'comment' && next.text.trim() === '그대로') return
      const px = toPx(d.value)
      if (!px) return
      const size = grow(px)
      d.value = `${size}px`
      // text-sm 처럼 줄 높이가 고정값이면 같은 비율로
      d.parent.each((s) => {
        const lh = s.type === 'decl' && s.prop === 'line-height' ? toPx(s.value) : null
        if (lh) s.value = `${Math.round((lh * size) / px)}px`
      })
    })
  },
})
plugin.postcss = true
export default plugin
