/* Mã vạch Code 128 (bộ B: ký tự ASCII in được) — không phụ thuộc thư viện ngoài.
 * Dùng:  Code128.svg('KS-0004', { module: 2, height: 70 })  -> phần tử <svg> (text: false để không in chữ dưới vạch)
 *        Code128.draw(canvas, 'KS-0004', 3, 90)
 */
(function (root) {
  'use strict';
  // Độ rộng vạch/khoảng của 107 ký hiệu (103–105: bắt đầu A/B/C, 106: kết thúc)
  const P = ['212222', '222122', '222221', '121223', '121322', '131222', '122213', '122312', '132212', '221213', '221312', '231212', '112232', '122132',
    '122231', '113222', '123122', '123221', '223211', '221132', '221231', '213212', '223112', '312131', '311222', '321122', '321221', '312212', '322112',
    '322211', '212123', '212321', '232121', '111323', '131123', '131321', '112313', '132113', '132311', '211313', '231113', '231311', '112133', '112331',
    '132131', '113123', '113321', '133121', '313121', '211331', '231131', '213113', '213311', '213131', '311123', '311321', '331121', '312113', '312311',
    '332111', '314111', '221411', '431111', '111224', '111422', '121124', '121421', '141122', '141221', '112214', '112412', '122114', '122411', '142112',
    '142211', '241211', '221114', '413111', '241112', '134111', '111242', '121142', '121241', '114212', '124112', '124211', '411212', '421112', '421211',
    '212141', '214121', '412121', '111143', '111341', '131141', '114113', '114311', '411113', '411311', '113141', '114131', '311141', '411131', '211412',
    '211214', '211232', '2331112'];

  // Chuỗi độ rộng xen kẽ vạch – khoảng, bắt đầu bằng vạch
  function widths(text) {
    if (!/^[\x20-\x7e]{1,40}$/.test(text)) throw new Error('Mã vạch chỉ nhận 1–40 ký tự ASCII.');
    const v = [104];                                   // bắt đầu bộ B
    for (const c of text) v.push(c.charCodeAt(0) - 32);
    let sum = 104;
    for (let i = 1; i < v.length; i++) sum += v[i] * i;
    v.push(sum % 103, 106);                            // ký tự kiểm tra + kết thúc
    return v.map((x) => P[x]).join('');
  }
  const QUIET = 10;                                    // lề trắng tối thiểu mỗi bên (số module)
  function bars(text) {
    const w = widths(text), out = [];
    let x = QUIET;
    for (let i = 0; i < w.length; i++) { const n = Number(w[i]); if (i % 2 === 0) out.push([x, n]); x += n; }
    return { bars: out, total: x + QUIET };
  }
  function svg(text, o) {
    const m = (o && o.module) || 2, hh = (o && o.height) || 70, NS = 'http://www.w3.org/2000/svg';
    const chu = !(o && o.text === false), cao = hh + (chu ? 22 : 0);
    const b = bars(text), el = document.createElementNS(NS, 'svg');
    const add = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); el.appendChild(e); return e; };
    el.setAttribute('viewBox', `0 0 ${b.total * m} ${cao}`);
    el.setAttribute('width', b.total * m); el.setAttribute('height', cao);
    el.setAttribute('role', 'img'); el.setAttribute('aria-label', 'Mã vạch ' + text);
    el.setAttribute('class', 'code128');
    add('rect', { x: 0, y: 0, width: b.total * m, height: cao, fill: '#fff' });
    for (const [x, n] of b.bars) add('rect', { x: x * m, y: 0, width: n * m, height: hh, fill: '#000' });
    if (chu) add('text', { x: (b.total * m) / 2, y: hh + 17, 'text-anchor': 'middle', 'font-family': 'monospace', 'font-size': 16, fill: '#000' }).textContent = text;
    return el;
  }
  function draw(canvas, text, m, hh) {
    m = m || 3; hh = hh || 90;
    const b = bars(text);
    canvas.width = b.total * m; canvas.height = hh;
    const g = canvas.getContext('2d');
    g.fillStyle = '#fff'; g.fillRect(0, 0, canvas.width, hh);
    g.fillStyle = '#000';
    for (const [x, n] of b.bars) g.fillRect(x * m, 0, n * m, hh);
  }
  const Code128 = { widths, svg, draw };
  if (typeof module !== 'undefined' && module.exports) module.exports = Code128; else root.Code128 = Code128;
})(typeof window !== 'undefined' ? window : globalThis);
