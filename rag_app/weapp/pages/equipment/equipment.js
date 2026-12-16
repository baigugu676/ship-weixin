const api = require('../../utils/api.js');
const exporter = require('../../utils/export.js');
// 惰性获取 app：模块顶层调用 getApp() 时 App() 可能尚未注册完成（返回 undefined），
// 会让 app.globalData 抛 "Cannot read property 'globalData' of undefined"。
const appInstance = () => {
  try {
    const instance = getApp();
    if (instance) return instance;
  } catch (error) {
    /* App 尚未注册，走下面的兜底对象 */
  }
  return { globalData: {} };
};
const meta = require('../../utils/equipment-meta.js');
const CORE_KEYS = meta.CORE_TABLES.map(t => t.key);
const LABELS = {
  ...meta.FIELD_LABELS,
  category: '类别', manufacturer: '制造商', location: '安装位置', commissioned_on: '投运日期',
  value: '参数值', description: '描述', performed_at: '检修日期', next_due_at: '下次检修日期',
};
const REQUIRED = meta.REQUIRED;
Page({
  data: {
    appearance: 'dark', fontSize: 16, loading: false, busy: false, error: '', notice: '', overview: null,
    counters: [], devices: [], sampleQuestions: [], datasets: meta.CORE_TABLES, datasetIndex: 0, fields: [], recordCards: [],
    canEdit: false, password: '', showForm: false, recordsLoading: false, recordsError: '',
  },
  schema: {},
  onShow() {
    if (!appInstance().globalData.userInfo) { wx.reLaunch({ url: '/pages/login/login' }); return; }
    this.setData({ ...appInstance().appearance(), canEdit: Number(appInstance().globalData.userInfo.role) === 1 });
    this.refresh();
  },
  onHide() { this.setData({ password: '' }); },
  onUnload() { this.setData({ password: '' }); },
  async onPullDownRefresh() { await this.refresh(); wx.stopPullDownRefresh(); },
  async refresh() {
    if (this.data.loading) return;
    this.setData({ loading: true, error: '' });
    try {
      const [overview, schema] = await Promise.all([api.getEquipmentOverview(), api.getEquipmentSchema()]);
      this.schema = schema.datasets || {};
      const maxAlarm = Math.max(1, ...(overview.devices || []).map(d => d.alarm_count));
      const maxFault = Math.max(1, ...(overview.devices || []).map(d => d.fault_count));
      // 新版后端多出分系统型号故障表；旧版后端只返回 5 张核心表
      const currentKey = this.currentDataset();
      const datasets = meta.ALL_TABLES.filter(t => this.schema[t.key]);
      const datasetIndex = Math.max(0, datasets.findIndex(t => t.key === currentKey));
      const counts = overview.counts || {};
      const counters = meta.CORE_TABLES.map(d => ({ title: d.title, count: counts[d.key] || 0 }));
      const systemKeys = meta.SYSTEM_TABLES.map(t => t.key).filter(key => this.schema[key]);
      if (systemKeys.length) counters.push({ title: '型号故障库', count: systemKeys.reduce((sum, key) => sum + (counts[key] || 0), 0) });
      this.setData({
        datasets: datasets.length ? datasets : meta.CORE_TABLES, datasetIndex,
        overview, sampleQuestions: overview.sample_questions || overview.demo_questions || [], counters,
        devices: (overview.devices || []).map(d => ({ ...d, alarmWidth: d.alarm_count / maxAlarm * 100, faultWidth: d.fault_count / maxFault * 100 })),
      });
      this.buildFields();
      await this.loadRecords();
    } catch (error) { this.setData({ error: error.message || '加载失败' }); }
    finally { this.setData({ loading: false }); }
  },
  currentDataset() {
    const table = this.data.datasets[this.data.datasetIndex] || this.data.datasets[0];
    return table ? table.key : 'equipment';
  },
  buildFields() {
    const dataset = this.currentDataset();
    const isSystem = !CORE_KEYS.includes(dataset);
    this.setData({ fields: (this.schema[dataset] || []).map(key => ({
      key, label: LABELS[key] || key, required: (REQUIRED[dataset] || []).includes(key), value: '',
      placeholder: key === 'severity'
        ? (isSystem ? 'info / warning / minor / major / critical' : 'warning / critical')
        : key.endsWith('_at') || key.endsWith('_on') ? 'YYYY-MM-DD 或 YYYY-MM-DD HH:mm:ss'
        : ['year_from', 'year_to', 'interval_hours'].includes(key) ? '整数，可留空' : '',
    })) });
  },
  goToDatabase() { wx.navigateTo({ url: '/pages/database/database' }); },
  async onDatasetChange(e) {
    this.setData({ datasetIndex: Number(e.detail.value), notice: '', showForm: false });
    this.buildFields();
    await this.loadRecords();
  },
  async loadRecords() {
    const dataset = this.currentDataset();
    this.setData({ recordsLoading: true, recordsError: '' });
    try {
      const data = await api.getEquipmentRecords(dataset);
      if (dataset !== this.currentDataset()) return;
      this.setData({ recordCards: (data.records || []).map((record, index) => ({
        id: record.id || index, title: record.equipment_name || record.name || record.component || record.equipment_code || record.code || record.record_id,
        cells: Object.entries(record).filter(([key]) => key !== 'id' && key !== 'equipment_id').map(([key, value]) => ({ label: LABELS[key] || key, value: value == null || value === '' ? '—' : String(value) })),
      })) });
    } catch (error) { this.setData({ recordCards: [], recordsError: error.message }); }
    finally { this.setData({ recordsLoading: false }); }
  },
  toggleForm() { this.setData({ showForm: !this.data.showForm }); },
  onFieldInput(e) { this.setData({ [`fields[${e.currentTarget.dataset.index}].value`]: e.detail.value }); },
  onPasswordInput(e) { this.setData({ password: e.detail.value }); },
  async saveRecord() {
    if (this.data.busy || !this.data.canEdit) return;
    if (!this.data.password) { wx.showToast({ title: '请填写管理员密码', icon: 'none' }); return; }
    const missing = this.data.fields.find(f => f.required && !f.value.trim());
    if (missing) { wx.showToast({ title: `请填写${missing.label}`, icon: 'none' }); return; }
    const payload = Object.fromEntries(this.data.fields.filter(f => f.value.trim()).map(f => [f.key, f.value.trim()]));
    this.setData({ busy: true, error: '', notice: '' });
    try {
      await api.saveEquipmentRecord(this.currentDataset(), payload, appInstance().globalData.userInfo.user_id, this.data.password);
      this.setData({ notice: '记录已保存，相同编号会更新原记录', password: '', showForm: false });
      await this.refresh();
    } catch (error) { this.setData({ error: error.message }); }
    finally { this.setData({ busy: false, password: '' }); }
  },
  chooseCSV() {
    if (this.data.busy || !this.data.canEdit) return;
    if (!this.data.password) { wx.showToast({ title: '请先填写管理员密码', icon: 'none' }); return; }
    const password = this.data.password;
    wx.chooseMessageFile({ count: 1, type: 'file', extension: ['csv'], success: (res) => this.importCSV(res.tempFiles[0], password) });
  },
  async importCSV(file, password = this.data.password) {
    if (!file || !/\.csv$/i.test(file.name || '') || file.size > 5 * 1024 * 1024) {
      this.setData({ error: '请选择 5MB 以内的 CSV 文件' }); return;
    }
    const dataset = this.currentDataset();
    const path = `${wx.env.USER_DATA_PATH}/equipment-import-${Date.now()}.csv`;
    this.setData({ busy: true, error: '', notice: '' });
    try {
      await new Promise((resolve, reject) => wx.getFileSystemManager().copyFile({ srcPath: file.path, destPath: path, success: resolve, fail: reject }));
      const data = await api.importEquipmentCSV(dataset, path, appInstance().globalData.userInfo.user_id, password);
      this.setData({ notice: `成功导入 ${data.processed} 条记录` });
      await this.refresh();
    } catch (error) { this.setData({ error: error.message || error.errMsg || '导入失败' }); }
    finally {
      this.setData({ busy: false, password: '' });
      wx.getFileSystemManager().unlink({ filePath: path, fail() {} });
    }
  },
  async downloadTemplate() {
    const dataset = this.currentDataset();
    try { await exporter.exportFile(`${dataset}.csv`, await api.getEquipmentTemplate(dataset)); }
    catch (error) { this.setData({ error: error.message || '模板导出失败' }); }
  },
  askDemo(e) {
    const chatPage = getCurrentPages().find(p => p.route === 'pages/chat/chat');
    if (chatPage?.data.isAnswering) { wx.showToast({ title: '请先等待当前回答完成', icon: 'none' }); return; }
    appInstance().globalData.pendingQuestion = e.currentTarget.dataset.question;
    wx.switchTab({ url: '/pages/chat/chat' });
  },
});
