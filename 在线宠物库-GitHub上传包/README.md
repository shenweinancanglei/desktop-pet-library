# Desktop Pet Library

桌面小宠物的免费在线宠物库。无需自建服务器：把本目录上传到公开 GitHub 仓库后，应用可通过 jsDelivr 或 GitHub Pages 读取 `catalog.json`，再按需下载单只 `.petpack`。

## 上传到 GitHub

1. 登录 GitHub，新建一个**公开**仓库，仓库名建议使用 `desktop-pet-library`。
2. 不要勾选自动生成 README（本包已经包含）。
3. 把本目录里的全部内容上传到仓库根目录，保持结构不变：

   ```text
   catalog.json
   README.md
   LICENSE-NOTICE.md
   pets/*.petpack
   previews/*.webp
   ```

4. 确认默认分支为 `main`，仓库根目录能直接看到 `catalog.json`。

## 应用读取地址

把下面地址中的 `用户名` 换成你的 GitHub 用户名：

```text
https://cdn.jsdelivr.net/gh/用户名/desktop-pet-library@main/catalog.json
```

宠物包和预览图在 `catalog.json` 中使用相对路径，例如 `pets/anya.petpack`、`previews/anya.webp`。应用应以 catalog 地址为基准拼接相对路径，这样切换镜像时不用改目录数据。

> jsDelivr 对分支内容有缓存，刚上传或更新后可能需要等一段时间才刷新。需要立即验证时，可先打开 GitHub 仓库确认文件已上传，再稍后重试 CDN 地址。

## GitHub Pages 备选

如果 jsDelivr 访问不稳定，可以开启 GitHub Pages：

1. 打开仓库 `Settings` → `Pages`。
2. `Source` 选择 `Deploy from a branch`。
3. Branch 选择 `main`，目录选择 `/ (root)`，保存。
4. 等待部署后，catalog 地址通常为：

   ```text
   https://用户名.github.io/desktop-pet-library/catalog.json
   ```

## 如何新增宠物

1. 准备一个应用可导入的 `.petpack`，文件名使用英文小写 slug，例如 `pets/new-pet.petpack`，不要用中文或空格。
2. 从宠物包中取出预览图，保存为 `previews/new-pet.webp`。
3. 计算宠物包大小和 SHA-256：

   ```bash
   wc -c < pets/new-pet.petpack
   sha256sum pets/new-pet.petpack
   ```

4. 在 `catalog.json` 的 `pets` 数组中新增一项，填写 `id`、`name`、`englishName`、`aliases`、`category`、`tags`、`author`、`source`、`license`、`version`、`sizeBytes`、`sha256`、`preview`、`download`。
5. 更新顶层 `updatedAt`，提交到 GitHub。应用下次刷新目录时即可看到新宠物，无需重新打包 APK。

更新已有宠物时，请同步更新 `version`、`sizeBytes` 和 `sha256`，避免应用校验失败或继续使用旧缓存。

## 版权与使用范围

本库中的宠物多为社区同人/AI 生成素材，**仅供个人、非商业使用**，不得售卖或用于付费皮肤、会员权益等商业用途。角色权利归各自权利方所有；每只宠物的作者、来源和许可见 `catalog.json`、`LICENSE-NOTICE.md` 以及宠物包内的 `credits.txt`。如权利方或作者要求下架，应及时从仓库和 catalog 中移除。
