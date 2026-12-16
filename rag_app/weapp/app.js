// app.js
App({
  globalData: {
    userInfo: null,
    settings: null,
    chats: [],
    deletedChatIds: [],
    selectedChatId: null,
    pendingQuestion: null,
    syncStatus: { state: 'idle', error: '', lastSyncedAt: null },
    // 真机/体验版必须用云端地址：127.0.0.1 / 局域网地址在手机上必然 connection refused
    apiBaseURL: 'https://02cf5fad37564a6e95274bac3b261b2a--8000.ap-shanghai2.cloudstudio.club',
  },

  onLaunch() {
    // 从存储恢复后端地址，但要防止旧的本地地址把真机带偏：
    // 只有在开发者工具里才允许 localhost / 局域网地址，真机一律用云端默认值。
    const stored = wx.getStorageSync('apiBaseURL');
    if (stored) {
      let isDevtools = false;
      try {
        isDevtools = String((wx.getSystemInfoSync() || {}).platform || '').toLowerCase() === 'devtools';
      } catch (error) {
        isDevtools = false;
      }
      const isLocalAddress = /^https?:\/\/(127\.0\.0\.1|localhost|0\.0\.0\.0|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/i.test(
        String(stored),
      );
      if (isDevtools || !isLocalAddress) {
        this.globalData.apiBaseURL = stored;
      } else {
        console.warn('[app] 已忽略本地后端地址（真机不可用）:', stored);
      }
    }
    // 尝试从本地存储恢复登录状态
    const userInfo = wx.getStorageSync('userInfo');
    const settings = wx.getStorageSync('settings');
    const chats = wx.getStorageSync('chats') || [];
    
    if (userInfo) {
      this.globalData.userInfo = userInfo;
      this.globalData.settings = settings;
      this.globalData.chats = chats;
      this.globalData.deletedChatIds = wx.getStorageSync('deletedChatIds') || [];
    }
    
    console.log('智能船舶问答小程序已启动');
    this.syncListeners = new Set();
    if (wx.onNetworkStatusChange) wx.onNetworkStatusChange(({ isConnected }) => {
      if (isConnected && this.globalData.userInfo) this.syncNow().catch(() => {});
    });
  },

  onShow() {
    clearInterval(this.syncTimer);
    this.syncTimer = setInterval(() => { if (this.globalData.userInfo) this.syncNow().catch(() => {}); }, 15000);
    if (this.globalData.userInfo) this.syncNow().catch(() => {});
  },
  onHide() { clearInterval(this.syncTimer); },

  subscribeSync(listener) {
    if (!this.syncListeners) this.syncListeners = new Set();
    this.syncListeners.add(listener);
    return () => this.syncListeners.delete(listener);
  },
  notifySync() { for (const listener of this.syncListeners || []) listener(this.globalData); },
  cacheKey() { return `ship-state:${this.globalData.apiBaseURL}:${this.globalData.userInfo?.user_id || ''}`; },
  cacheAccount() {
    if (this.globalData.userInfo) wx.setStorageSync(this.cacheKey(), {
      chats: this.globalData.chats, settings: this.globalData.settings, deletedChatIds: this.globalData.deletedChatIds,
    });
  },
  getCloudSync() {
    if (!this.globalData.userInfo) return null;
    const key = this.cacheKey();
    if (this.cloudSyncKey === key && this.cloudSync) return this.cloudSync;
    const api = require('./utils/api');
    const { createCloudSync } = require('./utils/cloud-sync');
    this.cloudSyncKey = key;
    const generation = this.cloudSyncGeneration = (this.cloudSyncGeneration || 0) + 1;
    this.cloudSync = createCloudSync({
      api, userId: this.globalData.userInfo.user_id,
      active: () => this.cloudSyncGeneration === generation && this.cloudSyncKey === key && this.cacheKey() === key,
      read: () => this.globalData,
      load: () => wx.getStorageSync(`${key}:pending`),
      save: pending => wx.setStorageSync(`${key}:pending`, pending),
      write: ({ chats, settings, deletedChatIds }) => {
        this.setChats(chats); this.setSettings(settings); this.setDeletedChatIds(deletedChatIds); this.notifySync();
      },
      status: patch => { this.globalData.syncStatus = { ...this.globalData.syncStatus, ...patch }; this.notifySync(); },
    });
    return this.cloudSync;
  },
  syncNow() { return this.getCloudSync()?.sync() || Promise.resolve(); },
  persistChats(chats) {
    this.setChats(chats);
    return this.globalData.settings?.autoSave === false ? Promise.resolve() : this.getCloudSync()?.chats(chats) || Promise.resolve();
  },
  persistSettings(patch) {
    this.setSettings({ ...this.globalData.settings, ...patch });
    const manager = this.getCloudSync();
    const result = manager?.settings(patch) || Promise.resolve();
    if (patch.autoSave === true) manager.chats(this.globalData.chats).catch(() => {});
    return result;
  },
  restoreAccount(data) {
    this.clearUserData(); this.setUserInfo(data.user);
    const cached = wx.getStorageSync(this.cacheKey()) || {};
    const { mergeChats } = require('./utils/chat-sync');
    const deleted = [...new Set([...(cached.deletedChatIds || []), ...(data.deleted_chat_ids || [])])];
    this.setSettings({ ...data.settings, ...((wx.getStorageSync(`${this.cacheKey()}:pending`) || {}).settings || {}) });
    this.setChats(mergeChats(cached.chats || [], data.chats || [], deleted));
    this.setDeletedChatIds(deleted);
  },

  setAPIBaseURL(value) {
    const url = String(value || '').trim().replace(/\/+$/, '');
    if (!/^https?:\/\/[^\s/?#]+(?::\d+)?(?:\/[^\s?#]*)?$/i.test(url)) throw new Error('请输入有效的 HTTP / HTTPS 后端地址');
    this.globalData.apiBaseURL = url;
    wx.setStorageSync('apiBaseURL', url);
  },

  setUserInfo(userInfo) {
    this.globalData.userInfo = userInfo;
    wx.setStorageSync('userInfo', userInfo);
  },

  setSettings(settings) {
    this.globalData.settings = settings;
    wx.setStorageSync('settings', settings);
    this.cacheAccount();
  },

  setChats(chats) {
    this.globalData.chats = (chats || []).filter(chat => !(this.globalData.deletedChatIds || []).includes(chat.id));
    wx.setStorageSync('chats', this.globalData.chats);
    this.cacheAccount();
  },

  setDeletedChatIds(ids) {
    this.globalData.deletedChatIds = [...new Set([...(this.globalData.deletedChatIds || []), ...(ids || [])])];
    wx.setStorageSync('deletedChatIds', this.globalData.deletedChatIds);
    this.setChats(this.globalData.chats.filter(c => !this.globalData.deletedChatIds.includes(c.id)));
  },

  appearance() {
    const settings = this.globalData.settings || {};
    let theme = settings.theme || 'dark';
    if (theme === 'system') theme = wx.getSystemInfoSync().theme || 'dark';
    return { appearance: theme === 'light' ? 'light' : 'dark', fontSize: Number(settings.fontSize) || 16 };
  },

  clearUserData() {
    this.cacheAccount();
    this.cloudSyncKey = null;
    this.cloudSyncGeneration = (this.cloudSyncGeneration || 0) + 1;
    this.cloudSync = null;
    this.globalData.userInfo = null;
    this.globalData.settings = null;
    this.globalData.chats = [];
    this.globalData.deletedChatIds = [];
    this.globalData.selectedChatId = null;
    this.globalData.pendingQuestion = null;
    this.globalData.syncStatus = { state: 'idle', error: '', lastSyncedAt: null };
    wx.removeStorageSync('deletedChatIds');
    wx.removeStorageSync('userInfo');
    wx.removeStorageSync('settings');
    wx.removeStorageSync('chats');
  }
});
