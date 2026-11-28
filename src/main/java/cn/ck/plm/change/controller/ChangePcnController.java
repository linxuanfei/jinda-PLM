/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.change.controller;

import cn.ck.plm.iam.dto.ApiResponse;
import cn.ck.plm.change.entity.ChangePcn;
import cn.ck.plm.change.service.api.ChangePcnService;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalDate;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * PCN（产品变更通知）端点。
 *
 * <p>发布入口挂在变更通告路径下（{@code /plm/change-notices/{oid}/pcn}），
 * 查询/维护挂在独立 {@code /plm/pcns} —— 发布是 ECN 生命周期的一步，列表是销售的使用入口。
 */
@RestController
public class ChangePcnController {

    private final ChangePcnService pcnService;
    private final ObjectMapper objectMapper;

    public ChangePcnController(ChangePcnService pcnService, ObjectMapper objectMapper) {
        this.pcnService = pcnService;
        this.objectMapper = objectMapper;
    }

    /** 发布 PCN（ECN 审批通过后） */
    @PostMapping("/api/plm/change-notices/{noticeOid}/pcn")
    public ApiResponse<Map<String, Object>> publish(@PathVariable String noticeOid,
                                                    @RequestBody(required = false) Map<String, Object> body) {
        try {
            Map<String, Object> payload = body != null ? body : new LinkedHashMap<>();
            LocalDate effectiveDate = null;
            if (payload.get("effectiveDate") != null) {
                effectiveDate = LocalDate.parse(String.valueOf(payload.get("effectiveDate")));
            }
            String summary = payload.get("summary") != null ? String.valueOf(payload.get("summary")) : null;
            ChangePcn pcn = pcnService.publishForNotice(noticeOid, effectiveDate, summary);
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("pcn", pcn);
            result.put("items", parseItems(pcn.getItemsJson()));
            return ApiResponse.ok(result);
        } catch (IllegalArgumentException e) {
            return ApiResponse.fail(400, e.getMessage());
        } catch (Exception e) {
            return ApiResponse.fail(500, "发布 PCN 失败: " + e.getMessage());
        }
    }

    /** PCN 列表（销售查看入口） */
    @GetMapping("/api/plm/pcns")
    public ApiResponse<List<ChangePcn>> list(@RequestParam(required = false) String keyword) {
        return ApiResponse.ok(pcnService.list(keyword));
    }

    /** PCN 详情（含新旧对照 items） */
    @GetMapping("/api/plm/pcns/{oid}")
    public ApiResponse<Map<String, Object>> detail(@PathVariable String oid) {
        ChangePcn pcn = pcnService.getByOid(oid);
        if (pcn == null) {
            return ApiResponse.fail(404, "PCN 不存在: " + oid);
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("pcn", pcn);
        result.put("items", parseItems(pcn.getItemsJson()));
        return ApiResponse.ok(result);
    }

    /** 按 ECN 查已发布的 PCN（未发布返回 data=null） */
    @GetMapping("/api/plm/pcns/by-notice/{noticeOid}")
    public ApiResponse<Map<String, Object>> byNotice(@PathVariable String noticeOid) {
        ChangePcn pcn = pcnService.getByNoticeOid(noticeOid);
        if (pcn == null) {
            return ApiResponse.ok(null);
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("pcn", pcn);
        result.put("items", parseItems(pcn.getItemsJson()));
        return ApiResponse.ok(result);
    }

    /** 删除（运维/测试清理；发布单是客户事实，正常流程不删） */
    @DeleteMapping("/api/plm/pcns/{oid}")
    public ApiResponse<Void> delete(@PathVariable String oid) {
        pcnService.deleteByOid(oid);
        return ApiResponse.ok();
    }

    private List<Map<String, Object>> parseItems(String itemsJson) {
        if (itemsJson == null || itemsJson.isBlank()) {
            return List.of();
        }
        try {
            return objectMapper.readValue(itemsJson, new TypeReference<List<Map<String, Object>>>() {});
        } catch (Exception e) {
            return List.of();
        }
    }
}
