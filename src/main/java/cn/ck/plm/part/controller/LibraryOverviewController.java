/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.part.controller;

import cn.ck.plm.document.entity.Document;
import cn.ck.plm.document.entity.DocumentIteration;
import cn.ck.plm.document.service.DocumentAccessGuard;
import cn.ck.plm.document.service.api.DocumentService;
import cn.ck.plm.base.util.UserContext;
import cn.ck.plm.iam.dto.ApiResponse;
import cn.ck.plm.part.entity.Part;
import cn.ck.plm.part.entity.PartDescribeLink;
import cn.ck.plm.part.entity.PartIteration;
import cn.ck.plm.part.service.api.PartDescribeLinkService;
import cn.ck.plm.part.service.api.PartService;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 企业资源「料号清单」带版本信息的视图（2026-11-30 用户要求）。
 *
 * <p>背景：企业资源 → 连接器料号 / 线束料号 列表原来只有料号/名称/类型/创建时间，
 * 用户上传了图纸新版本后在企业页看不到任何版本信息，也不知道图纸改到哪一版。
 * 该接口在原有 {@code /api/parts/library} 数据上补两块：
 * <ul>
 *   <li>料号版本：最新迭代的 {@code displayVersion} + 生命周期状态 + 检出状态</li>
 *   <li>图纸版本：最新迭代上 DESCRIBES 关联的第一份文档（图纸/规格书）的版本、编号、名称</li>
 * </ul>
 *
 * <p>为了不破坏既有调用方，保留原 {@code /api/parts/library} 不动，新增 {@code /overview}。
 */
@RestController
@RequestMapping("/api/parts/library")
public class LibraryOverviewController {

    private final PartService partService;
    private final PartDescribeLinkService describeLinkService;
    private final DocumentService documentService;
    private final ObjectMapper objectMapper;
    /** 模具图纸等受限文档的可见性判定（企业页也不能把受限图纸的编号/名字/版本露出去） */
    private final DocumentAccessGuard documentAccessGuard;

    public LibraryOverviewController(PartService partService,
                                     PartDescribeLinkService describeLinkService,
                                     DocumentService documentService,
                                     ObjectMapper objectMapper,
                                     DocumentAccessGuard documentAccessGuard) {
        this.partService = partService;
        this.describeLinkService = describeLinkService;
        this.documentService = documentService;
        this.objectMapper = objectMapper;
        this.documentAccessGuard = documentAccessGuard;
    }

    /**
     * 料号清单 + 版本概况。
     *
     * @param typeCodes 逗号分隔的类型编码（与 /library 同口径，空 = 不过滤）
     * @param keyword   料号/名称模糊匹配（与 /library 同口径）
     */
    @GetMapping("/overview")
    public ApiResponse<List<Map<String, Object>>> overview(@RequestParam(required = false) String typeCodes,
                                                           @RequestParam(required = false) String keyword) {
        List<String> codes = new ArrayList<>();
        if (typeCodes != null && !typeCodes.trim().isEmpty()) {
            for (String c : typeCodes.split(",")) {
                if (!c.trim().isEmpty()) {
                    codes.add(c.trim());
                }
            }
        }
        List<Part> parts = partService.findLibraryParts(codes, keyword);
        List<Map<String, Object>> result = new ArrayList<>();
        for (Part part : parts) {
            Map<String, Object> row = objectMapper.convertValue(part,
                    new TypeReference<Map<String, Object>>() {});
            fillPartVersion(row, part);
            fillDrawingVersion(row, part);
            result.add(row);
        }
        return ApiResponse.ok(result);
    }

    /** 料号版本：最新迭代的显示版本 / 状态 / 检出 */
    private void fillPartVersion(Map<String, Object> row, Part part) {
        PartIteration latest = latestIteration(part.getOid());
        if (latest == null) {
            return;
        }
        row.put("displayVersion", latest.getDisplayVersion());
        row.put("partCheckedOut", latest.isCheckedOut());
        if (latest.getStatus() != null) {
            row.put("statusCode", latest.getStatus().getCode());
            String statusName = latest.getStatus().getDisplayName();
            row.put("statusName", statusName != null ? statusName : latest.getStatus().getName());
        }
    }

    /** 图纸版本：最新迭代上 DESCRIBES 关联文档的最新版本（没有关联文档时留空） */
    private void fillDrawingVersion(Map<String, Object> row, Part part) {
        PartIteration latest = latestIteration(part.getOid());
        if (latest == null) {
            return;
        }
        List<PartDescribeLink> links;
        try {
            links = describeLinkService.findByPartIteration(latest.getOid());
        } catch (Exception e) {
            return;
        }
        if (links == null || links.isEmpty()) {
            return;
        }
        // 2026-11-30（审查问题 2 + 权限口径）：优先「图纸/规格书」——一个料号常同时挂
        // 规格书 + 图纸 + DFMEA，取最新挂的那份会把 DFMEA 显示到「图纸版本」列；
        // 同时受限文档（模具图纸）对无权者完全不露出（编号/名称/版本都不给）。
        boolean restrictedAllowed = documentAccessGuard.mayViewRestricted(UserContext.get());
        PartDescribeLink link = null;
        Document doc = null;
        for (PartDescribeLink candidate : links) {
            Document d;
            try {
                d = documentService.findByOid(candidate.getDocMasterOid());
            } catch (Exception ignored) {
                continue;
            }
            if (d == null) {
                continue;
            }
            String typeCode = d.getTypeDefinitionCode();
            if (documentAccessGuard.isRestrictedType(typeCode) && !restrictedAllowed) {
                continue;
            }
            if (link == null) {
                link = candidate;   // 回退：第一条可见文档
                doc = d;
            }
            if ("DOC_DRAWING".equals(typeCode) || "DOC_SPEC".equals(typeCode)) {
                link = candidate;
                doc = d;
                break;              // 图纸/规格书优先
            }
        }
        if (link == null || doc == null) {
            return;
        }
        row.put("drawingDocOid", link.getDocMasterOid());
        try {
            if (doc == null) {
                return;
            }
            row.put("drawingDocNumber", doc.getNumber());
            row.put("drawingDocName", doc.getName());
            row.put("drawingDocType", doc.getTypeDefinitionCode());
            List<DocumentIteration> docIts = documentService.findIterationsByMaster(doc.getOid());
            if (docIts != null && !docIts.isEmpty()) {
                DocumentIteration docLatest = docIts.stream()
                        .filter(DocumentIteration::isLatest)
                        .findFirst()
                        .orElse(docIts.get(docIts.size() - 1));
                Map<String, Object> drawing = new HashMap<>();
                drawing.put("version", docLatest.getDisplayVersion());
                drawing.put("number", doc.getNumber());
                drawing.put("name", doc.getName());
                drawing.put("typeDefinitionCode", doc.getTypeDefinitionCode());
                drawing.put("oid", doc.getOid());
                row.put("drawingVersion", docLatest.getDisplayVersion());
                row.put("drawing", drawing);
            }
        } catch (Exception e) {
            // 文档读取失败不影响清单本身（版本列显示为空即可）
        }
    }

    private PartIteration latestIteration(String partOid) {
        try {
            List<PartIteration> its = partService.findIterationsByMaster(partOid);
            if (its == null || its.isEmpty()) {
                return null;
            }
            return its.stream().filter(PartIteration::isLatest).findFirst()
                    .orElse(its.get(its.size() - 1));
        } catch (Exception e) {
            return null;
        }
    }
}
