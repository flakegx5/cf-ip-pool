# cf-ip-pool

每小时自动汇总网上公开的 Cloudflare 优选 IP 列表,每个 IP 注明出处。

- 数据文件:[`pool.json`](pool.json)(每个 IP 一行)
- 收集脚本:[`collect.py`](collect.py)(只用 Python 标准库)
- 定时任务:[`.github/workflows/collect.yml`](.github/workflows/collect.yml),每小时第 17 分钟(UTC)运行

## 数据格式

```json
{
 "updated": "收集时间(UTC)",
 "window_h": 24,
 "count_now": "本次各来源里的 IP 数",
 "count_window": "加上 24 小时内消失的,文件里的 IP 总数",
 "sources": [ "每个来源本次的拉取情况:条数、来源自身更新时间、是否成功" ],
 "ips": {
  "1.2.3.4": {"src": ["出处", "..."], "first": "首次出现时间", "gone": "从所有来源消失的时间,仍在则为 null"}
 }
}
```

- 只收 443 端口的公网 IPv4。
- 一个 IP 从所有来源消失后再保留 24 小时;很多列表半小时一换,这样能攒下一天里出现过的 IP。
- 本仓库只做收集,不测速、不评价,也不包含任何节点或订阅。

## 来源

数据版权归各原作者,感谢他们的公开分享。能直接拿到原作者数据的一律直连原作者,不经第三方转手。

| 出处标记 | 原始地址 |
|---|---|
| `bestcf/...` | [free-nodes/bestcf](https://github.com/free-nodes/bestcf) 汇总库(即 [bestcf.pages.dev](https://bestcf.pages.dev/)),及其实时站 bestcf.tools12345.com;其中各列表的原作者见该仓库说明 |
| `JieChaoCC/cf-ip-auto` | https://github.com/JieChaoCC/cf-ip-auto |
| `LancelotRar/best-cf-ips` | https://github.com/LancelotRar/best-cf-ips |
| `ahang39/router` | https://github.com/ahang39/router |
| `cmliu/WorkerVless2sub` | https://github.com/cmliu/WorkerVless2sub |
| `einsitang/my-fast-cf-ip` | https://github.com/einsitang/my-fast-cf-ip |
| `gshtwy/CF-DNS-Clone` | https://github.com/gshtwy/CF-DNS-Clone |
| `meishero/cf-bestip` | https://github.com/meishero/cf-bestip |
| `fnxa0524/best-cf` | https://github.com/fnxa0524/best-cf |
| `cdngogo/CFIP` | https://github.com/cdngogo/CFIP |
| `bigshark1024/cfip` | https://github.com/bigshark1024/cfip |
| `Romaluo/cf-ip` | https://github.com/Romaluo/cf-ip |
| `xianyuyimu/cfip` | https://github.com/xianyuyimu/cfip |
| `200111226011qw-debug/cf-ip-screener` | https://github.com/200111226011qw-debug/cf-ip-screener |
| `burylove-baby/cf-ips` | https://github.com/burylove-baby/cf-ips |
| `joname1/BestCFip` | https://github.com/joname1/BestCFip |
| `hubbylei/bestcf` | https://github.com/hubbylei/bestcf |
| `yuanxiawan/cfipv4db`、`yuanxiawan/ipscan-pages` | https://github.com/yuanxiawan |
| `ymyuuu/IPDB` | https://github.com/ymyuuu/IPDB |
| `love-ztm/cfip` | https://github.com/love-ztm/cfip |
| `svip-s/cloudflare_ip` | https://github.com/svip-s/cloudflare_ip |
| `MJZ 联通`、`MJZ 电信` | https://cf.junzhen.qzz.io/(作者 HandsomeMJZ) |
| `CM IP库(港新日韩台澳)` | https://zip.cm.edu.kg/all.txt(作者 cmliu),只取香港、新加坡、日本、韩国、台湾、澳门 |

如果你是某个来源的作者、不希望被收录,请开 issue,我们会移除。
