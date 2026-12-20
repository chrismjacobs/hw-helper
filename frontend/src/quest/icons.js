// Task and checklist icons: 24×24 stroke shapes (focusMode.MD A.5), rendered by QuestIcon.vue.
const P = (d) => ({ t: 'path', a: { d } })
const C = (cx, cy, r) => ({ t: 'circle', a: { cx, cy, r } })
const R = (x, y, width, height, rx) => ({ t: 'rect', a: { x, y, width, height, rx } })

export const ICONS = {
  math: [P('M7 4v6M4 7h6'), P('M14 7h6'), P('M4.5 15.5l5 5M9.5 15.5l-5 5'), P('M14 16h6M14 20h6')],
  pen: [P('M16 3l5 5L9 20H4v-5z'), P('M13 6l5 5')],
  book: [P('M3 5c3-1.5 6-1.5 9 0v15c-3-1.5-6-1.5-9 0z'), P('M21 5c-3-1.5-6-1.5-9 0v15c3-1.5 6-1.5 9 0z')],
  list: [P('M9 6h11M9 12h11M9 18h11'), C(4.5, 6, 1.2), C(4.5, 12, 1.2), C(4.5, 18, 1.2)],
  star: [P('M12 2.5l2.9 6 6.6.8-4.9 4.6 1.3 6.5L12 17.2l-5.9 3.2 1.3-6.5L2.5 9.3l6.6-.8z')],
  tick: [P('M5 12.5l4.5 4.5L19 7.5')],
  door: [R(5, 3, 14, 18, 1), C(15, 12, 1)],
  water: [P('M6 4h12l-1.5 16h-9z'), P('M7 9h10')],
  tissue: [R(3, 11, 18, 9, 1), P('M9 11c0-3 1.5-5 3-7 1.5 2 3 4 3 7')],
  pencil: [P('M16 3l5 5L9 20H4v-5z'), P('M13 6l5 5')],
  eraser: [P('M8 20l-5-5 10-10 8 8-7 7z'), P('M8 10l6 6')],
  ruler: [R(2, 8, 20, 8, 1), P('M6 8v3M10 8v4M14 8v3M18 8v4')],
  desk: [P('M2 9h20'), P('M4 9v11M20 9v11'), R(8, 4, 8, 5, 1)],
  pause: [R(6, 4, 4, 16, 1), R(14, 4, 4, 16, 1)],
  cloud: [P('M7 18h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6 11a3.5 3.5 0 0 0 1 7z')],
}
