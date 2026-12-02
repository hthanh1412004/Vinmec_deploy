/* Bộ tạo mã QR tối giản, không phụ thuộc thư viện ngoài (chạy offline).
 * Chế độ byte (UTF-8), mức sửa lỗi M, phiên bản 1–10 (tối đa 213 byte), tự chọn mặt nạ có điểm phạt thấp nhất.
 * Dùng:  const qr = QR.encode('https://...');  qr.size, qr.get(x, y) -> true nếu ô đen;  QR.draw(canvas, text, px, ganh)
 */
(function (root) {
  'use strict';
  // [byte sửa lỗi mỗi khối, [số khối, byte dữ liệu mỗi khối], ...] theo mức M
  const EC = { 1: [10, [1, 16]], 2: [16, [1, 28]], 3: [26, [1, 44]], 4: [18, [2, 32]], 5: [24, [2, 43]], 6: [16, [4, 27]],
    7: [18, [4, 31]], 8: [22, [2, 38], [2, 39]], 9: [22, [3, 36], [2, 37]], 10: [26, [4, 43], [1, 44]] };
  const ALIGN = { 1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50] };
  const BIT_DU = { 1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0, 9: 0, 10: 0 };

  // Trường Galois GF(256), đa thức 0x11D
  const EXP = new Array(512), LOG = new Array(256);
  for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x & 256) x ^= 0x11d; }
  for (let i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
  const mul = (a, b) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);

  function rsDaThuc(n) {
    let g = [1];
    for (let i = 0; i < n; i++) {
      const ng = new Array(g.length + 1).fill(0);
      for (let j = 0; j < g.length; j++) { ng[j] ^= g[j]; ng[j + 1] ^= mul(g[j], EXP[i]); }
      g = ng;
    }
    return g;
  }
  function rsDu(data, n) {
    const g = rsDaThuc(n), r = new Array(n).fill(0);
    for (const b of data) {
      const f = b ^ r.shift(); r.push(0);
      for (let i = 0; i < n; i++) r[i] ^= mul(g[i + 1], f);
    }
    return r;
  }

  function utf8(text) { return Array.from(new TextEncoder().encode(text)); }
  const tongDuLieu = (v) => EC[v].slice(1).reduce((s, [n, d]) => s + n * d, 0);

  function maHoa(text) {
    const bytes = utf8(text);
    let v = 1;
    for (; v <= 10; v++) {
      const dem = v <= 9 ? 8 : 16;
      if (4 + dem + bytes.length * 8 <= tongDuLieu(v) * 8) break;
    }
    if (v > 10) throw new Error('Đường dẫn quá dài để tạo mã QR (tối đa 213 ký tự).');
    const bits = [];
    const push = (val, len) => { for (let i = len - 1; i >= 0; i--) bits.push((val >>> i) & 1); };
    push(0b0100, 4); push(bytes.length, v <= 9 ? 8 : 16);
    bytes.forEach((b) => push(b, 8));
    const cap = tongDuLieu(v) * 8;
    push(0, Math.min(4, cap - bits.length));
    while (bits.length % 8) bits.push(0);
    for (let pad = 0xEC; bits.length < cap; pad ^= 0xEC ^ 0x11) push(pad, 8);
    const data = [];
    for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(''), 2));

    // chia khối, tính byte sửa lỗi, xen kẽ
    const [soEc] = EC[v], khoi = [];
    let pos = 0;
    for (const [n, d] of EC[v].slice(1)) for (let i = 0; i < n; i++) { const dl = data.slice(pos, pos + d); pos += d; khoi.push({ dl, ec: rsDu(dl, soEc) }); }
    const out = [], maxD = Math.max(...khoi.map((k) => k.dl.length));
    for (let i = 0; i < maxD; i++) khoi.forEach((k) => { if (i < k.dl.length) out.push(k.dl[i]); });
    for (let i = 0; i < soEc; i++) khoi.forEach((k) => out.push(k.ec[i]));
    return { v, words: out };
  }

  function veMaTran(v, words) {
    const size = 17 + 4 * v;
    const m = Array.from({ length: size }, () => new Array(size).fill(false));
    const fn = Array.from({ length: size }, () => new Array(size).fill(false));
    const set = (x, y, dark) => { m[y][x] = dark; fn[y][x] = true; };
    for (let i = 0; i < size; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
    const finder = (cx, cy) => {
      for (let dy = -4; dy <= 4; dy++) for (let dx = -4; dx <= 4; dx++) {
        const d = Math.max(Math.abs(dx), Math.abs(dy)), x = cx + dx, y = cy + dy;
        if (x >= 0 && x < size && y >= 0 && y < size) set(x, y, d !== 2 && d !== 4);
      }
    };
    finder(3, 3); finder(size - 4, 3); finder(3, size - 4);
    const al = ALIGN[v];
    for (let i = 0; i < al.length; i++) for (let j = 0; j < al.length; j++) {
      if ((i === 0 && j === 0) || (i === 0 && j === al.length - 1) || (i === al.length - 1 && j === 0)) continue;
      for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) set(al[i] + dx, al[j] + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
    }
    if (v >= 7) {
      let rem = v;
      for (let i = 0; i < 12; i++) rem = (rem << 1) ^ ((rem >>> 11) * 0x1F25);
      const bits = (v << 12) | rem;
      for (let i = 0; i < 18; i++) { const b = ((bits >>> i) & 1) === 1, a = size - 11 + (i % 3), c = Math.floor(i / 3); set(a, c, b); set(c, a, b); }
    }
    // chỗ dành cho bit định dạng (vẽ thật sau khi chọn mặt nạ)
    for (let i = 0; i < 9; i++) { fn[8][i] = true; fn[i][8] = true; }
    for (let i = 0; i < 8; i++) { fn[8][size - 1 - i] = true; fn[size - 1 - i][8] = true; }
    set(8, size - 8, true); // ô đen cố định

    let i = 0;
    for (let right = size - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (let vert = 0; vert < size; vert++) for (let j = 0; j < 2; j++) {
        const x = right - j, up = ((right + 1) & 2) === 0, y = up ? size - 1 - vert : vert;
        if (!fn[y][x] && i < words.length * 8) { m[y][x] = ((words[i >>> 3] >>> (7 - (i & 7))) & 1) === 1; i++; }
      }
    }
    return { size, m, fn };
  }

  const MAT_NA = [
    (x, y) => (x + y) % 2 === 0, (x, y) => y % 2 === 0, (x) => x % 3 === 0, (x, y) => (x + y) % 3 === 0,
    (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0, (x, y) => ((x * y) % 2) + ((x * y) % 3) === 0,
    (x, y) => ((((x * y) % 2) + ((x * y) % 3)) % 2) === 0, (x, y) => ((((x + y) % 2) + ((x * y) % 3)) % 2) === 0,
  ];

  function veDinhDang(m, size, mask) {
    const data = (0 << 3) | mask; // mức M = 00
    let rem = data;
    for (let i = 0; i < 10; i++) rem = (rem << 1) ^ ((rem >>> 9) * 0x537);
    const bits = ((data << 10) | rem) ^ 0x5412;
    const bit = (i) => ((bits >>> i) & 1) === 1;
    for (let i = 0; i <= 5; i++) m[i][8] = bit(i);
    m[7][8] = bit(6); m[8][8] = bit(7); m[8][7] = bit(8);
    for (let i = 9; i < 15; i++) m[8][14 - i] = bit(i);
    for (let i = 0; i < 8; i++) m[8][size - 1 - i] = bit(i);
    for (let i = 8; i < 15; i++) m[size - 15 + i][8] = bit(i);
    m[size - 8][8] = true;
  }

  function diemPhat(m, size) {
    let p = 0, den = 0;
    const dong = (get) => {
      for (let a = 0; a < size; a++) {
        let run = 1, s = '';
        for (let b = 0; b < size; b++) {
          const c = get(a, b); s += c ? '1' : '0';
          if (b > 0 && c === get(a, b - 1)) { run++; if (run === 5) p += 3; else if (run > 5) p++; } else run = 1;
        }
        p += 40 * ((s.match(/(?=10111010000)/g) || []).length + (s.match(/(?=00001011101)/g) || []).length);
      }
    };
    dong((y, x) => m[y][x]); dong((x, y) => m[y][x]);
    for (let y = 0; y < size - 1; y++) for (let x = 0; x < size - 1; x++) {
      const c = m[y][x]; if (c === m[y][x + 1] && c === m[y + 1][x] && c === m[y + 1][x + 1]) p += 3;
    }
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (m[y][x]) den++;
    p += (Math.ceil(Math.abs(den * 20 - size * size * 10) / (size * size)) - 1) * 10;
    return p;
  }

  function encode(text, ep) { // ep (0–7): ép dùng một mặt nạ, chỉ để kiểm thử
    const { v, words } = maHoa(text);
    const base = veMaTran(v, words), size = base.size;
    let tot = null, diem = Infinity;
    for (let mask = 0; mask < 8; mask++) {
      if (ep !== undefined && mask !== ep) continue;
      const m = base.m.map((r) => r.slice());
      for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (!base.fn[y][x] && MAT_NA[mask](x, y)) m[y][x] = !m[y][x];
      veDinhDang(m, size, mask);
      const d = diemPhat(m, size);
      if (d < diem) { diem = d; tot = m; }
    }
    return { size, version: v, get: (x, y) => tot[y][x] === true, matrix: tot };
  }

  // Vẽ lên canvas: px = số điểm ảnh mỗi ô, ganh = viền trắng (ô) theo chuẩn tối thiểu 4
  function draw(canvas, text, px, ganh) {
    px = px || 8; ganh = ganh == null ? 4 : ganh;
    const q = encode(text), n = (q.size + ganh * 2) * px;
    canvas.width = n; canvas.height = n;
    const g = canvas.getContext('2d');
    g.fillStyle = '#FFFFFF'; g.fillRect(0, 0, n, n);
    g.fillStyle = '#000000';
    for (let y = 0; y < q.size; y++) for (let x = 0; x < q.size; x++) if (q.get(x, y)) g.fillRect((x + ganh) * px, (y + ganh) * px, px, px);
    return q;
  }

  const QR = { encode, draw };
  if (typeof module !== 'undefined' && module.exports) module.exports = QR; else root.QR = QR;
})(typeof window !== 'undefined' ? window : globalThis);
