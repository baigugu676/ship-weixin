// pages/settings/settings.js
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

Page({
  data: {
    settings: {},
    appearance: 'dark',
    fontSize: 16,
    themes: ['深色', '浅色', '跟随系统'],
    themeIndex: 0,
    userRole: 0,
    error: '',
    userAvatarText: 'CP',
    apiBaseURL: '',
    showLogoutModal: false,
    syncText: '尚未同步', connectionStatus: '', testingConnection: false,
  },

  onShow() {
    if (!appInstance().globalData.userInfo) {
      wx.redirectTo({ url: '/pages/login/login' });
      return;
    }
    this.loadSettings();
    if (this.unsubscribeSync) this.unsubscribeSync();
    this.unsubscribeSync = appInstance().subscribeSync(() => this.loadSettings());
    const userId = appInstance().globalData.userInfo.user_id;
    const revision = this.settingsRevision || 0;
    appInstance().syncNow().then(() => {
      if (appInstance().globalData.userInfo?.user_id !== userId || (this.settingsRevision || 0) !== revision) return;
      this.loadSettings();
    }).catch(() => this.setData({ error: '无法加载云端设置，正在使用本机设置' }));
  },
  onHide() { if (this.unsubscribeSync) this.unsubscribeSync(); },
  onUnload() { if (this.unsubscribeSync) this.unsubscribeSync(); },

  loadSettings() {
    if (this.isEditing) return;
    const settings = api.normalizeSettings(appInstance().globalData.settings);
    const nickname = settings.nickname || 'Captain Park';
    const avatarText = nickname.split(' ').map(n => n[0]).join('').slice(0, 2).toUpperCase();
    
    this.setData({
      settings,
      ...appInstance().appearance(),
      themeIndex: Math.max(0, ['dark', 'light', 'system'].indexOf(settings.theme)),
      userRole: Number(appInstance().globalData.userInfo?.role || 0),
      userAvatarText: avatarText,
      apiBaseURL: appInstance().globalData.apiBaseURL,
      syncText: ({ idle: '尚未同步', syncing: '正在同步', pending: '有待补传记录', synced: '已与网页端同步', offline: '离线保存，联网后自动补传' })[appInstance().globalData.syncStatus.state],
      error: appInstance().globalData.syncStatus.error || '',
    });
  },

  onSwitchChange(e) {
    const key = e.currentTarget.dataset.key;
    const value = e.detail.value;
    
    const settings = { ...this.data.settings, [key]: value };
    this.setData({ settings });
    
    appInstance().setSettings(settings);
    this.saveSettings({ [key]: value });
  },

  onInputBlur(e) {
    this.isEditing = false;
    const key = e.currentTarget.dataset.key;
    const value = e.detail.value;
    
    const settings = { ...this.data.settings, [key]: value };
    this.setData({ settings });
    
    appInstance().setSettings(settings);
    this.saveSettings({ [key]: value });
  },
  onInputFocus() { this.isEditing = true; },

  async saveSettings(settings) {
    this.settingsRevision = (this.settingsRevision || 0) + 1;
    try {
      const userId = appInstance().globalData.userInfo.user_id;
      await appInstance().persistSettings(settings);
      if (appInstance().globalData.userInfo?.user_id !== userId) return;
      this.setData({ error: '' });
      this.loadSettings();
    } catch (err) {
      console.warn('保存设置失败:', err.message);
      this.setData({ error: '设置已保存在本机，联网后会自动补传' });
    }
  },
  async syncNow() {
    try { await appInstance().syncNow(); wx.showToast({ title: '同步完成', icon: 'success' }); }
    catch (error) { this.setData({ error: error.message }); }
  },
  async exportPersonalData() {
    const { neo4jPassword, ...settings } = appInstance().globalData.settings || {};
    try {
      await exporter.exportFile(`ship-personal-${Date.now()}.json`, JSON.stringify({
        exportTime: new Date().toISOString(), settings, chats: appInstance().globalData.chats,
      }, null, 2));
    } catch (error) { this.setData({ error: error.message || '导出失败' }); }
  },
  copyServerURL() { wx.setClipboardData({ data: appInstance().globalData.apiBaseURL }); },
  async testConnection() {
    if (this.data.testingConnection) return;
    this.setData({ testingConnection: true, connectionStatus: '' });
    try {
      const data = await api.getEquipmentOverview(10000);
      this.setData({ connectionStatus: `连接正常 · ${data.counts?.equipment || 0} 台设备` });
    } catch (error) { this.setData({ connectionStatus: `连接失败：${error.message}` }); }
    finally { this.setData({ testingConnection: false }); }
  },

  onThemeChange(e) {
    const value = ['dark', 'light', 'system'][Number(e.detail.value)];
    appInstance().setSettings({ ...this.data.settings, theme: value });
    this.loadSettings(); this.saveSettings({ theme: value });
  },
  onSliderChange(e) {
    const key = e.currentTarget.dataset.key;
    const value = Number(e.detail.value);
    appInstance().setSettings({ ...this.data.settings, [key]: value });
    this.loadSettings(); this.saveSettings({ [key]: value });
  },
  goToEquipment() { wx.navigateTo({ url: '/pages/equipment/equipment' }); },
  goToHistory() { wx.switchTab({ url: '/pages/history/history' }); },
  showLogoutModal() {
    this.setData({ showLogoutModal: true });
  },

  hideLogoutModal() {
    this.setData({ showLogoutModal: false });
  },

  preventBubble() {},

  confirmLogout() {
    this.setData({ showLogoutModal: false });
    const chatPage = getCurrentPages().find(p => p.route === 'pages/chat/chat');
    if (chatPage) chatPage.stopStreams();
    appInstance().clearUserData();
    wx.reLaunch({ url: '/pages/login/login' });
  },
});
