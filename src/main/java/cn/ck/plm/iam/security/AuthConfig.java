/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.iam.security;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.ResourceHandlerRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

import jakarta.annotation.PostConstruct;
import java.nio.file.Path;
import java.nio.file.Paths;

/**
 * Web MVC 配置 —— 注册认证拦截器并设置白名单、静态资源映射。
 */
@Configuration
public class AuthConfig implements WebMvcConfigurer {

    private static final Logger log = LoggerFactory.getLogger(AuthConfig.class);

    private final AuthInterceptor authInterceptor;

    @Value("${plm.storage.base-path}")
    private String rawBasePath;

    private Path basePath;

    public AuthConfig(AuthInterceptor authInterceptor) {
        this.authInterceptor = authInterceptor;
    }

    @PostConstruct
    void initBasePath() {
        this.basePath = Paths.get(rawBasePath).toAbsolutePath().normalize();
        log.info("文件存储根目录: {}", basePath);
    }

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(authInterceptor)
                .addPathPatterns("/api/**")
                .excludePathPatterns(
                        "/api/auth/login",
                        "/api/auth/logout",
                        "/api/auth/verify",
                        // 2026-11-28 外网开放前关闭开放注册：/api/tenants/register 移出白名单，
                        // 匿名请求被拦截器拦下（401），不再「注册即激活」。
                        "/api/notifications/**",
                        // ckfiles / attachments 不再整段放行：只有 GET/HEAD（预览、下载、GLB 流）匿名可读，
                        // 由 AuthInterceptor 按请求方法判断。上传若匿名，CKFile 会落到默认租户，
                        // 之后按当前租户查不到 → CAD 转换报"源文件不存在"（2026-10-23）。
                        // CAD 转换器回调：调用方是转换器进程，没有用户会话。
                        // 不走 token 校验，改用服务间共享令牌在控制器内校验（见 CadConvertCallbackController）。
                        "/api/internal/cad/**",
                        // 二维图纸转换器回调/源件：同上，控制器内用共享令牌 + 签名双重校验
                        "/api/internal/drawing/**",
                        "/error"
                );
    }

    @Override
    public void addResourceHandlers(ResourceHandlerRegistry registry) {
        // 2026-11-30（P0 修复）：原 `/**` 全根映射让任何人拿到 storagePath 即可匿名下载任何文件，
        // 整段绕过 /api/ckfiles 的角色控制（实测模具图纸 /files 目录匿名 200）。
        // 收紧为仅 /media 目录（图片素材库，公开资产）：/files 目录一律不再静态对外，
        // 只能走 /api/ckfiles/{oid}/stream|download（控制器内有受限文档守卫）。
        String location = basePath.toUri().toString();
        if (!location.endsWith("/")) location += "/";
        log.info("文件资源映射: /*/media/** -> {}", location);
        registry.addResourceHandler("/*/media/**")
                .addResourceLocations(location)
                .setCachePeriod(0);
    }
}
