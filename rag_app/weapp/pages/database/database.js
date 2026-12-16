const api = require('../../utils/api.js');
const meta = require('../../utils/equipment-meta.js');
// 惰性获取 app：模块顶层调用 getApp() 时 App() 可能尚未注册完成（返回 undefined）
const appInstance = () => {
  try {
    const instance = getApp();
    if (instance) return instance;
  } catch (error) {
    /* App 尚未注册，走下面的兜底对象 */
  }
  return { globalData: {} };
};

const PAGE_SIZE = 20;

Page({
  data: {
    appearance: 'dark', fontSize: 16,
    tables: [], current: 'equipment', currentTitle: '设备台账',
    tab: 'data', schema: '', keyword: '',
    page: 0, pageCount: 1, filteredCount: 0, totalCount: 0, pageCards: [],
    loading: false, error: '',
  },
  rows: [],
  columns: [],
  datasets: {},

  onLoad() {
    if (!appInstance().globalData.userInfo) { wx.reLaunch({ url: '/pages/login/login' }); return; }
    this.setData(appInstance().appearance());
    this.loadMeta();
  },
  async onPullDownRefresh() {
    await this.loadMeta();
    wx.stopPullDownRefresh();
  },

  async loadMeta() {
    this.setData({ error: '' });
    try {
      const [schema, status] = await Promise.all([api.getEquipmentSchema(), api.getEquipmentStatus()]);
      this.datasets = schema.datasets || {};
      const counts = status.counts || {};
      // 只列出后端实际提供的表：旧版后端没有分系统表时不显示
      const available = meta.ALL_TABLES.filter(t => !Object.keys(this.datasets).length || this.datasets[t.key]);
      const tables = available.map(t => ({ ...t, count: counts[t.key] == null ? '—' : counts[t.key] }));
      this.setData({ tables, schema: schema.schema || '' });
    } catch (error) {
      this.setData({ error: `无法读取数据库结构：${error.message || '网络异常'}` });
      if (!this.data.tables.length) this.setData({ tables: meta.ALL_TABLES.map(t => ({ ...t, count: '—' })) });
    }
    await this.loadRecords();
  },

  async selectTable(e) {
    const key = e.currentTarget.dataset.key;
    if (key === this.data.current && this.data.tab === 'data') return;
    const table = meta.ALL_TABLES.find(t => t.key === key);
    this.setData({ current: key, currentTitle: table ? table.title : key, tab: 'data', keyword: '' });
    await this.loadRecords();
  },

  switchTab(e) { this.setData({ tab: e.currentTarget.dataset.tab }); },

  async loadRecords() {
    const dataset = this.data.current;
    this.setData({ loading: true, error: '' });
    try {
      const data = await api.getEquipmentRecords(dataset, 200);
      if (dataset !== this.data.current) return;
      this.rows = data.records || [];
      const declared = this.datasets[dataset];
      const columns = Array.isArray(declared) && declared.length ? declared.slice() : (this.rows.length ? Object.keys(this.rows[0]) : []);
      // 记录表接口会额外带出设备编号/名称，放到最前面便于辨认
      ['equipment_name', 'equipment_code'].forEach(key => {
        if (this.rows.length && key in this.rows[0] && !columns.includes(key)) columns.unshift(key);
      });
      this.columns = columns;
      this.setData({ totalCount: this.rows.length, page: 0 });
      this.renderPage();
    } catch (error) {
      if (dataset !== this.data.current) return;
      this.rows = [];
      this.setData({ totalCount: 0, filteredCount: 0, pageCards: [], pageCount: 1, error: error.message || '读取失败' });
    } finally {
      if (dataset === this.data.current) this.setData({ loading: false });
    }
  },

  onKeyword(e) {
    this.setData({ keyword: e.detail.value, page: 0 });
    this.renderPage();
  },

  prevPage() {
    if (this.data.page <= 0) return;
    this.setData({ page: this.data.page - 1 });
    this.renderPage();
  },
  nextPage() {
    if (this.data.page + 1 >= this.data.pageCount) return;
    this.setData({ page: this.data.page + 1 });
    this.renderPage();
  },

  renderPage() {
    const words = String(this.data.keyword || '').trim().toLowerCase();
    const columns = this.columns;
    const filtered = words
      ? this.rows.filter(row => columns.some(column => String(row[column] == null ? '' : row[column]).toLowerCase().includes(words)))
      : this.rows;
    const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    const page = Math.min(this.data.page, pageCount - 1);
    const pageCards = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map((row, index) => ({
      id: row.id != null ? row.id : `${page}-${index}`,
      title: row.equipment_name || row.name || row.component || row.record_id || row.code || `第 ${page * PAGE_SIZE + index + 1} 行`,
      cells: columns
        .filter(column => column !== 'id' && column !== 'equipment_id')
        .map(column => ({
          label: meta.FIELD_LABELS[column] || column,
          value: row[column] == null || row[column] === '' ? '空' : String(row[column]),
          empty: row[column] == null || row[column] === '',
        })),
    }));
    this.setData({ page, pageCount, filteredCount: filtered.length, pageCards });
  },

  copySchema() {
    if (this.data.schema) wx.setClipboardData({ data: this.data.schema });
  },
});
