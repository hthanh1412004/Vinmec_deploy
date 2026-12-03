const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const source = readFileSync(join(__dirname, '../app/web/app.js'), 'utf8').replace(/boot\(\);\s*$/, '');
const storage = () => {
  const data = new Map();
  return { getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, value), removeItem: key => data.delete(key) };
};
function tab(localStorage = storage()) {
  const ctx = vm.createContext({ localStorage, sessionStorage: storage(), URLSearchParams,
    document: { addEventListener() {}, getElementById: () => null, querySelector: () => null },
    window: { addEventListener() {}, scrollTo() {} }, history: { pushState() {}, replaceState() {} }, setTimeout() {} });
  vm.runInContext(source + '\nrender = () => {};', ctx);
  return { ctx, run: code => vm.runInContext(code, ctx), json: code => JSON.parse(vm.runInContext('JSON.stringify(' + code + ')', ctx)) };
}
function draft(t) {
  t.run(`S.cfg = {}; S.moi = {ma:'MKABCDEF',demo:true}; S.moiKhoa='privateABC123';
    S.d=blank(); S.d.ho_ten='USER DRAFT'; S.d.cong_ty={ma:'VINFAST',ten:'Vinfast'};
    S.screen='giay_to'; save(); rememberInvitation();`);
}

test('opening the same invitation preserves the draft until the user chooses to resume', async () => {
  const t = tab(); draft(t);
  t.ctx.response = { ma: 'MKABCDEF', ho_ten: 'OLD PLACEHOLDER', ngay_sinh: '1990-01-01', gioi_tinh: 'Nam', sdt: '0900000000', cong_ty: {ma:'VINFAST',ten:'Vinfast'}, da_khai: false };
  t.run(`S.moi=null; S.moiKhoa=''; S.d=blank(); S.resume=null; S.screen='ca_nhan'; api=async()=>response;`);
  await t.run(`traMa({m:activeInvitation().token},{demo:true,resume:true})`);
  assert.equal(t.run('S.resume.d.ho_ten'), 'USER DRAFT');
  assert.equal(t.run('S.resume.screen'), 'giay_to');
  assert.equal(t.run('S.d.ho_ten'), '');
  assert.equal(JSON.parse(t.ctx.localStorage.getItem('ksk_ban_nhap_v1:MKABCDEF')).d.ho_ten, 'USER DRAFT');
  assert.deepEqual(t.json('activeInvitation()'), {token:'privateABC123',demo:true});
});

test('completed invitation restores the barcode screen instead of starting a blank form', async () => {
  const t = tab(); draft(t); t.run('clearDraft()');
  t.ctx.response = {ma:'MKABCDEF',ho_ten:'USER DRAFT',ngay_sinh:'1990-01-01',gioi_tinh:'Nam',sdt:'0900000000',cong_ty:{ma:'VINFAST',ten:'Vinfast'},da_khai:true,ma_dk:'KS-9001'};
  t.run('api=async()=>response; S.resume=null');
  await t.run(`traMa({m:activeInvitation().token},{demo:true,resume:true})`);
  assert.equal(t.run('S.screen'), 'da_dang_ky');
  assert.equal(t.run('S.xemMa'), true);
  assert.equal(t.ctx.localStorage.getItem('ksk_ban_nhap_v1:MKABCDEF'), null);
});

test('an active invitation stays in its own browser tab', () => {
  const local = storage(), first = tab(local), second = tab(local); draft(first);
  assert.equal(second.run('activeInvitation()'), null);
  first.run('forgetInvitation()');
  assert.equal(first.run('activeInvitation()'), null);
});

test('blocked or corrupt session storage does not break manual entry', () => {
  const t = tab();
  t.ctx.sessionStorage = {getItem(){throw Error('blocked')},setItem(){throw Error('blocked')},removeItem(){throw Error('blocked')}};
  assert.equal(t.run('activeInvitation()'), null);
  assert.doesNotThrow(() => draft(t));
  assert.doesNotThrow(() => t.run('forgetInvitation()'));
});
