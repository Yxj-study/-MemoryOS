# 移动端构建与权限说明（Android / iOS / PWA）

拾忆（MemoryOS）移动端基于 **React + TypeScript + Capacitor** 构建，内置 **Local-First 无服务器引擎**（不依赖电脑常驻 FastAPI 后端）。

---

## 1. 当前构建与验证状态（诚实标注）

| 平台 | 工程与代码状态 | 二进制/真机状态 |
| :--- | :--- | :--- |
| **PWA（移动端浏览器）** | 已完成 `manifest.webmanifest`、`sw.js` 离线缓存与五栏响应式界面 | 已通过 Playwright 移动端视口（390×844）与纯无服务器离线实测 |
| **Android（Capacitor）** | 已生成完整 `frontend/android/` 原生工程、图标与配置 | **待验证（本机缺少 JDK 17 与 Android SDK，未编译 `.apk` 与真机实测）** |
| **iOS（Capacitor）** | 已生成完整 `frontend/ios/` 原生工程与配置 | **待验证（缺少 macOS / Xcode 与 Apple 签名证书，未生成 `.ipa`）** |

---

## 2. Android APK 构建步骤（需 JDK 17 + Android Studio / Android SDK）

```bash
cd frontend
npm install
npm run build
npx cap sync android

# 方式 A：使用 Android Studio 打开 frontend/android 进行真机调试或生成签名 APK
npx cap open android

# 方式 B：命令行构建 Debug / Release APK（需已配置 JAVA_HOME=JDK17 与 ANDROID_HOME）
cd android
./gradlew assembleDebug
# Release 构建前请在 android/app/build.gradle 配置你自己的 keystore 签名信息：
./gradlew assembleRelease
```

### Android 权限中文说明

| 权限 | 用途说明 | 是否必需 |
| :--- | :--- | :--- |
| `INTERNET` | 仅在你主动配置第三方云端模型或开启局域网同步时使用 | 可选（离线纯本地可关闭网络） |
| `ACCESS_NETWORK_STATE` | 判断当前是否处于离线或局域网状态，切换离线提示 | 推荐 |
| `CAMERA` / 相册读取 | 仅在你点击首页「拍照」记录随手记忆时请求一次授权 | 可选，按需申请 |
| `RECORD_AUDIO` | 仅在你点击「语音」按钮时单次触发语音转文字，**严禁后台监听** | 可选，按需申请 |

---

## 3. iOS 构建与真机签名说明（需 macOS + Xcode 15+）

```bash
cd frontend
npm install
npm run build
npx cap sync ios
npx cap open ios
```

在 Xcode 中：
1. 选择 `App` Target → `Signing & Capabilities`，勾选 `Automatically manage signing` 并选择你的个人 Apple Developer Team。
2. 在 `Info.plist` 中核对已有的中文权限用途说明（相机 `NSCameraUsageDescription`、麦克风 `NSMicrophoneUsageDescription`、本地网络 `NSLocalNetworkUsageDescription`）。
3. 连接真机后点击 Run 即可测试；若需分发 TestFlight / App Store，使用 Product → Archive 签名上传。
