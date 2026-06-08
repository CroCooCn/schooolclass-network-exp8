# 计算机网络实践 08：简易 Web 代理服务器实验报告

## 一、实验目的

本实验根据课件要求，使用 Python 编写一个简易 Web 代理服务器。浏览器先访问本地代理服务器，代理服务器解析目标网址后，优先从本地缓存中读取响应内容；如果缓存不存在，则由代理服务器代替浏览器向目标服务器发送 HTTP 请求，将响应返回给浏览器并保存到本地缓存中。

## 二、实验内容与要求

1. 使用浏览器通过 `127.0.0.1:8080/<目标网址>` 访问网页。
2. 代理服务器接收并解析浏览器的 `GET` 请求。
3. 代理服务器先在本地缓存目录中查找目标网址对应的缓存文件。
4. 如果缓存命中，直接读取本地缓存并返回给浏览器。
5. 如果缓存未命中，代理服务器向目标服务器发送请求，接收响应后返回给浏览器，并把响应内容写入本地缓存。
6. 程序需要能够处理 HTML、图片等不同类型的对象。

## 三、实验环境

- 操作系统：Windows
- 编程语言：Python 3
- 主要标准库：`http.server`、`http.client`、`urllib.parse`、`json`、`hashlib`
- 默认监听地址：`127.0.0.1:8080`
- 缓存目录：`cache/`

## 四、系统设计

程序文件为 `proxy_server.py`，核心模块如下：

| 模块 | 功能 |
| --- | --- |
| `ProxyRequestHandler` | 接收浏览器请求，处理 `GET` 方法，返回缓存或远程响应 |
| `canonicalize_target()` | 将浏览器请求路径转换为标准 URL |
| `load_from_cache()` | 根据目标 URL 查找本地缓存 |
| `save_to_cache()` | 保存响应状态、响应头和响应体 |
| `fetch_from_origin()` | 代理服务器向目标服务器发送请求 |

缓存采用 URL 的 SHA-256 值作为文件名，避免目标网址中包含 `/`、`?`、`:` 等字符导致文件名不合法。每个缓存对象包含两个文件：

- `*.json`：保存原始 URL、状态码、响应说明和响应头。
- `*.body`：保存响应体的二进制内容。

这种方式既能缓存 HTML 文本，也能缓存图片等二进制对象。

## 五、关键代码说明

### 1. 请求目标解析

浏览器可以使用课件中的访问方式：

```text
http://127.0.0.1:8080/www.example.com/
```

程序会将 `/www.example.com/` 自动补全为：

```text
http://www.example.com/
```

同时也支持：

```text
http://127.0.0.1:8080/http://www.example.com/index.html
```

### 2. 缓存查找

服务器收到请求后，首先根据标准化后的 URL 计算 SHA-256 文件名，然后检查 `cache/` 目录中是否存在对应的元数据文件和响应体文件。如果存在，则直接读取缓存并返回，响应头中会包含：

```text
X-Proxy-Cache: HIT
```

### 3. 缓存未命中处理

如果缓存不存在，程序使用 `http.client.HTTPConnection` 或 `HTTPSConnection` 向目标服务器发送 `GET` 请求。收到响应后，程序会过滤逐跳首部，重新计算 `Content-Length`，把响应返回给浏览器，并保存到本地缓存。此时响应头中会包含：

```text
X-Proxy-Cache: MISS
```

## 六、运行步骤

1. 在项目目录中启动代理服务器：

```powershell
python proxy_server.py
```

2. 浏览器访问：

```text
http://127.0.0.1:8080/www.example.com/
```

3. 第一次访问时，服务器本地没有缓存，会向目标网站请求内容并缓存。

4. 再次访问相同网址时，服务器直接从本地缓存读取内容并返回。

## 七、实验结果

本项目已完成以下验证：

1. 第一次请求同一 URL 时，代理服务器返回 `X-Proxy-Cache: MISS`，表示从目标服务器获取内容。
2. 第二次请求同一 URL 时，代理服务器返回 `X-Proxy-Cache: HIT`，表示从本地缓存读取内容。
3. 缓存目录中生成了对应的 `.json` 和 `.body` 文件。
4. 响应体以二进制方式保存和返回，因此可处理网页、图片等对象。

本地验证时，先启动一个临时源站服务器，再通过代理服务器请求同一个页面两次，结果如下：

```text
OriginPort   : 50864
ProxyPort    : 50865
FirstStatus  : 200
FirstCache   : MISS
SecondStatus : 200
SecondCache  : HIT
BodiesEqual  : True
CacheFiles   : 2
```

其中 `CacheFiles: 2` 表示缓存目录中生成了一个 `.json` 元数据文件和一个 `.body` 响应体文件。

示例响应头：

```text
HTTP/1.1 200 OK
Content-Type: text/html
Content-Length: ...
X-Proxy-Cache: MISS
```

再次请求后：

```text
HTTP/1.1 200 OK
Content-Type: text/html
Content-Length: ...
X-Proxy-Cache: HIT
```

## 八、问题与解决

1. URL 不能直接作为 Windows 文件名使用。

   解决方法：使用 SHA-256 对 URL 编码，将哈希值作为缓存文件名，同时在 `.json` 文件中保存原始 URL。

2. 图片等对象不能按文本方式处理。

   解决方法：响应体统一使用二进制方式读取、保存和返回。

3. 原始响应中的 `Transfer-Encoding`、`Connection` 等逐跳首部不能直接转发。

   解决方法：过滤逐跳首部，并根据实际响应体长度重新设置 `Content-Length`。

## 九、实验总结

本实验实现了一个简易缓存代理服务器，完成了浏览器请求解析、本地缓存查找、代理转发、响应缓存和缓存命中返回等功能。通过本实验，加深了对 HTTP 请求与响应格式、代理服务器工作流程、本地缓存机制以及二进制网络数据处理方式的理解。

## 十、提交文件

- `proxy_server.py`
- `README.md`
- `experiment_report.md`
- `计算机网络实践_08_proxy_server_1121.pptx`
