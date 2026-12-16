// pages/login/login.js
const api = require('../../utils/api.js');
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
    userId: '',
    password: '',
    showPassword: false,
    loading: false,
    error: '',
    apiBaseURL: '',
    showServerConfig: false,
  },

  onLoad() {
    this.setData({ apiBaseURL: appInstance().globalData.apiBaseURL });
    // 如果已登录，直接跳转到聊天页
    if (appInstance().globalData.userInfo) {
      wx.switchTab({ url: '/pages/chat/chat' });
    }
  },

  toggleServerConfig() { this.setData({ showServerConfig: !this.data.showServerConfig }); },
  onServerInput(e) { this.setData({ apiBaseURL: e.detail.value }); },
  saveServerConfig() {
    try {
      appInstance().setAPIBaseURL(this.data.apiBaseURL);
      this.setData({ apiBaseURL: appInstance().globalData.apiBaseURL, error: '', showServerConfig: false });
      wx.showToast({ title: '后端地址已保存', icon: 'success' });
    } catch (error) { this.setData({ error: error.message }); }
  },
  onUserIdInput(e) {
    this.setData({ userId: e.detail.value, error: '' });
  },

  onPasswordInput(e) {
    this.setData({ password: e.detail.value, error: '' });
  },

  togglePassword() {
    this.setData({ showPassword: !this.data.showPassword });
  },

  async handleLogin() {
    const { userId, password } = this.data;
    
    if (!userId.trim() || !password) {
      this.setData({ error: '请输入用户名和密码' });
      return;
    }

    this.setData({ loading: true, error: '' });

    try {
      const data = await api.login(userId.trim(), password);
      
      if (data.ok && data.user) {
        // 保存用户数据
        appInstance().restoreAccount({ ...data, settings: api.normalizeSettings(data.settings) });

        wx.showToast({
          title: '登录成功',
          icon: 'success',
          duration: 1500,
        });

        setTimeout(() => {
          wx.switchTab({ url: '/pages/chat/chat' });
        }, 500);
      } else {
        this.setData({ error: data.detail || '登录失败' });
      }
    } catch (err) {
      this.setData({ error: err.message || '网络错误，请检查后端服务' });
    } finally {
      this.setData({ loading: false });
    }
  },
});
