# JX 手机模拟 App

仅本地模拟，不连接私人账户。App 内嵌同一版本的 JX-Mobile.html，行情从设备直接访问。后台暂停。模拟记录在各自的 WebView 保存，不与电脑或浏览器共享。不同系统可能不支持下载网页生成的备份，先确认已保存再卸载。APK 为调试签名，跨版本无法保证原地更新。

## Android

下载完整仓库，准备 Node.js 22、JDK 21 和带 Android SDK 35 的 Android Studio。在仓库目录运行以下命令。已有生成工程时用 npm run refresh 替代 npm run android。

```sh
cd mobile
npm install
npm run android
npx cap open android
```

在 Android Studio 选择设备运行或生成 APK。需要长期覆盖更新时请使用自己保管的固定签名密钥并递增 versionCode，切勿把密钥提交到仓库。

## iOS

Mac 安装 Node.js 22 和 Xcode，打开 Xcode 完成首次设置。在完整仓库运行以下命令。已有生成工程时用 npm run refresh 替代 npm run ios。

```sh
cd mobile
npm install
npm run ios
npx cap open ios
```

在 Xcode 的 App Target 中选择 Signing & Capabilities，设置自己的 Team 和唯一 Bundle Identifier。选模拟器或已授权 iPhone 运行。TestFlight 分发需 Apple Developer Program 资格、App Store Connect 应用记录和签名归档。使用 Product → Archive → Distribute App 上传，处理完成后添加测试员。本项目不含任何开发者证书或 IPA。上线前还需审核隐私、行情权限与当地合规要求。
