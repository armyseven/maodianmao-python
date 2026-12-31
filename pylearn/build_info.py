"""构建标识（由 CI / build_apk.sh 在打包前自动写入，不要手改）。

这里的值是**本地开发时的默认**。真正的 APK 里会由
`.github/workflows/build-apk.yml` 的「写入 build_info」步骤在
`briefcase create` 之前覆盖成本次构建的版本号和时间戳。

曾经因为 workflow 缺这一步，APK 里带着仓库里的旧值 0.3.1，
「检测更新」显示「当前版本 0.3.1」而仓库已经是 0.0.0.3。
"""

BUILD_ID = "0.0.1.4-dev"
VERSION = "0.0.1.4"
