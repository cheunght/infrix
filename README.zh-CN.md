# Infrix

[English README](README.md) · [Rocky Linux 9 中文安装文档](docs/DEPLOYMENT.zh-CN.md) · [中文手工部署文档](docs/MANUAL_DEPLOYMENT.zh-CN.md)

Infrix 是一套基于 Django 与 Vue 3 构建的自托管企业级 IT 资产管理（ITAM）与机房机柜可视化运维平台，将硬件全生命周期台账、可视化机柜规划、维保与维修管理、软件许可、备件库存、资产盘点以及组织权限治理统一在同一中英双语（`zh-CN` / `en-US`）工作台中。

![Infrix 首页控制台](docs/images/dashboard.jpg)

## 核心功能

- **运维工作台与消息提醒**：统一首页 KPI 概览与设备类型下钻、待处理事项视图（未关闭故障、维保/许可到期、低库存备件、逾期盘点任务）以及交互式通知抽屉。
- **资产台账与自定义报表**：完整资产全生命周期管理、批量操作、四页签资产详情抽屉（支持一键定位机柜与快速报修）、二维码标签打印、自定义字段集与标签，以及支持字段勾选、CSV/Excel 导出与模板保存的自定义报表生成器。
- **位置管理与可视化机柜视图**：数据中心 / 机房 / 机柜多级管理、带容量条的交互式 U 位图、连续空闲 U 位匹配、已上架设备筛选、机房全局矩阵视图（Room Overview Matrix），以及支持 A4 打印、PNG/SVG 实时预览的海报级导出。
- **维修、维保与成本分析**：故障报修工单流转、维保到期预警、批量续保以及维修成本统计分析。
- **软件许可与备件库存**：许可席位分配与到期提醒、备件台账、出入库流水记录及低库存预警。
- **盘点中心**：按位置、部门或分类创建盘点任务，支持实时盘点进度追踪、差异核对与盘点报告。
- **组织人员与权限治理**：用户、部门、人员名录（支持查看名下资产与离职一键交接）、预置 RBAC 角色、细粒度数据范围控制，以及带实时连接诊断的 LDAP / Active Directory 目录集成。
- **系统管理与运维保障**：系统参数配置、自定义品牌（应用名称、Logo、浏览器图标）、SMTP 邮件配置与每日摘要投递日志、可筛选导出的审计操作日志、系统运行状态检查、Web 端备份与恢复以及受控系统重置。

## 技术栈

| 层级 | 技术选型 |
| --- | --- |
| **后端** | Python 3.11+、Django 5.2、Django REST Framework、`drf-spectacular`、`ldap3`、`openpyxl`、Gunicorn |
| **前端** | Node.js 22 / 24+、Vue 3、TypeScript、Vite 6、Element Plus、Vue Router、`vue-i18n`、`qrcode` |
| **数据库** | MariaDB（生产环境） · SQLite（本地开发） |
| **部署运维** | Rocky Linux 9.x 自动安装器、Nginx、systemd、发布验收与备份恢复脚本 |

## 目录结构

```text
.
├── backend/              # Django REST API、管理命令与数据库迁移
├── frontend/             # Vue 3 + TypeScript + Element Plus 前端应用
├── deploy/               # Rocky Linux 9 安装器、环境模板、入口诊断与发布验收脚本
├── docs/                 # 中英文安装指南、安装流程说明与手工部署文档
├── scripts/              # 生产配置校验与发布包构建工具
└── deploy-to-remote.sh   # 远程 SSH 同步与部署助手
```

## 本地开发

### 环境要求

- Python 3.11+
- Node.js 22+（或 24+）与 npm

### 1. 启动后端（默认使用 SQLite）

```bash
cd backend
./setup.sh                  # 创建 .venv、安装依赖、执行迁移并初始化预置数据
./run.sh createsuperuser    # 创建本地管理员账号（首次启动）
./run.sh runserver          # 启动 API 服务：http://127.0.0.1:8000
```

> 可选开发环境变量请参阅 [backend/.env.example](backend/.env.example)。

### 2. 启动前端

```bash
cd frontend
npm install
npm run dev                 # 启动 Vite 开发服务器：http://localhost:5173（自动代理 /api -> :8000）
```

类型检查与生产构建：

```bash
npm --prefix frontend run build
```

## 生产部署

官方自动安装目标为 **Rocky Linux 9.x**。在项目根目录或解压后的发布包目录执行：

```bash
sudo bash deploy/install.sh
```

首次安装时，安装器会询问访问地址、数据库方式和 HTTPS 方式，自动保存生产配置，并在终端引导创建首个管理员。已有部署再次执行同一命令时，会复用原配置并执行原地升级。

### 使用包含预构建前端的发布包

```bash
mkdir /tmp/infrix-release
tar -xzf infrix-release.tar.gz -C /tmp/infrix-release
cd /tmp/infrix-release
sudo bash deploy/install.sh
```

### 从管理终端远程同步部署

```bash
./deploy-to-remote.sh <ssh-target>
```

远程助手支持 `--config /服务器上的绝对路径` 和 `--non-interactive`。用于生产主机前，请先阅读安装文档。

## 部署后验收

使用随附安装器部署后，可执行完整的只读验收：

```bash
sudo env BASE_URL=https://<hostname> bash deploy/verify-release.sh
```

该检查会验证生产安全配置、Django 检查与迁移、核心数据表、机柜 U 位完整性、静态资源、API、前端路由和 Nginx 入口。入口诊断也可以单独执行：

```bash
bash deploy/doctor.sh https://<hostname>
```

## 文档导航

| 主题 | 中文文档 | English |
| --- | --- | --- |
| Rocky Linux 9 自动安装与升级 | [DEPLOYMENT.zh-CN.md](docs/DEPLOYMENT.zh-CN.md) | [INSTALL_VM.md](docs/INSTALL_VM.md) |
| 本机 MariaDB 备份与恢复 | [本机备份与恢复](docs/DEPLOYMENT.zh-CN.md#本机备份与恢复) | [Local Backup & Restore](docs/INSTALL_VM.md#local-backup--restore) |
| 安装向导、中断恢复、发布包与 HTTPS 验收 | [INSTALLER_WORKFLOW.zh-CN.md](docs/INSTALLER_WORKFLOW.zh-CN.md) | [INSTALLER_WORKFLOW.md](docs/INSTALLER_WORKFLOW.md) |
| 其他 Linux 发行版手工部署 | [MANUAL_DEPLOYMENT.zh-CN.md](docs/MANUAL_DEPLOYMENT.zh-CN.md) | [MANUAL_DEPLOYMENT.md](docs/MANUAL_DEPLOYMENT.md) |
| 生产环境配置示例 | [deploy/infrix.env.example](deploy/infrix.env.example) | [deploy/infrix.env.example](deploy/infrix.env.example) |
