/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.part.service.impl;

import cn.ck.plm.base.util.UserContext;
import cn.ck.plm.bom.dto.BomSubstituteGroupVO;
import cn.ck.plm.bom.dto.BomSubstituteVO;
import cn.ck.plm.bom.entity.BomLinks;
import cn.ck.plm.bom.entity.BomSubstituteGroup;
import cn.ck.plm.bom.entity.BomSubstituteGroupMember;
import cn.ck.plm.bom.entity.BomSubstituteLink;
import cn.ck.plm.bom.mapper.BomLinksMapper;
import cn.ck.plm.bom.mapper.BomSubstituteGroupMapper;
import cn.ck.plm.bom.mapper.BomSubstituteLinkMapper;
import cn.ck.plm.cls.service.api.ClsIbaDataService;
import cn.ck.plm.document.entity.EngDocPartLink;
import cn.ck.plm.document.mapper.EngDocPartLinkMapper;
import cn.ck.plm.part.entity.PartDescribeLink;
import cn.ck.plm.part.entity.PartReferenceLink;
import cn.ck.plm.part.mapper.PartDescribeLinkMapper;
import cn.ck.plm.part.mapper.PartReferenceLinkMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * 零件「版本级数据」复制器 —— 把一个零件版本上挂的、随版本走的数据整份带到另一个版本上。
 *
 * <p>为什么要它：BOM、关联文档（{@code ck_doc_part_link}）、工程数据关联
 * （{@code ck_eng_doc_part_link}）、分类 IBA 值，挂接粒度都是<b>零件迭代</b>。
 * 检出（新小版本）、修订（新大版本）都会新建一个迭代 oid，若不复制，新版本上这些数据会
 * 凭空消失 —— 用户看到的只是「BOM 空了、文档没了、图纸没了」。
 *
 * <p>调用方：{@code PartCheckoutProvider#checkout}（检出）与
 * {@code PartServiceImpl#newViewVersion}（修订，ECN 执行 {@code object.promote} 走同一条路）。
 * 两处必须调用同一实现，否则迟早分叉。
 *
 * <p>复制口径（与检出旧实现保持一致）：
 * <ul>
 *   <li>BOM 行连同行上的局部替代、成组替代一起复制（成组替代的原料侧成员重指到新行）；</li>
 *   <li>关联文档 DESCRIBES / REFERENCE 整份复制，文档侧 oid 不变（文档本身不随零件升版）；</li>
 *   <li>工程数据构建规则整份复制，工程数据侧 oid 不变；</li>
 *   <li>分类 IBA 值按新迭代 oid 复制一份。</li>
 * </ul>
 * 实体 IBA（型态码等，{@code ck_type_iba_data}）挂在零件主数据 oid 上，不随版本走，无需复制。
 *
 * <p>不复制的东西：双向替代（已是主数据级）、AML/AVL（主数据级）、检出状态（由调用方自己设）。
 */
@Component
public class PartVersionDataCloner {

    private static final Logger log = LoggerFactory.getLogger(PartVersionDataCloner.class);

    private final ClsIbaDataService clsIbaDataService;
    private final BomLinksMapper bomLinksMapper;
    private final BomSubstituteLinkMapper bomSubstituteLinkMapper;
    private final BomSubstituteGroupMapper bomSubstituteGroupMapper;
    private final PartDescribeLinkMapper partDescribeLinkMapper;
    private final PartReferenceLinkMapper partReferenceLinkMapper;
    private final EngDocPartLinkMapper engDocPartLinkMapper;

    public PartVersionDataCloner(ClsIbaDataService clsIbaDataService,
                                 BomLinksMapper bomLinksMapper,
                                 BomSubstituteLinkMapper bomSubstituteLinkMapper,
                                 BomSubstituteGroupMapper bomSubstituteGroupMapper,
                                 PartDescribeLinkMapper partDescribeLinkMapper,
                                 PartReferenceLinkMapper partReferenceLinkMapper,
                                 EngDocPartLinkMapper engDocPartLinkMapper) {
        this.clsIbaDataService = clsIbaDataService;
        this.bomLinksMapper = bomLinksMapper;
        this.bomSubstituteLinkMapper = bomSubstituteLinkMapper;
        this.bomSubstituteGroupMapper = bomSubstituteGroupMapper;
        this.partDescribeLinkMapper = partDescribeLinkMapper;
        this.partReferenceLinkMapper = partReferenceLinkMapper;
        this.engDocPartLinkMapper = engDocPartLinkMapper;
    }

    /**
     * 把一个版本上的版本级数据整份复制到另一个版本。
     *
     * @param sourceIterationOid 源零件迭代 oid
     * @param targetIterationOid 目标零件迭代 oid（新版本）
     * @param clsOid             零件分类 oid（为 null 时跳过分类 IBA 复制）
     * @param user               操作人（为空时取 {@link UserContext#get()}）
     */
    public void cloneVersionData(String sourceIterationOid, String targetIterationOid,
                                 String clsOid, String user) {
        if (sourceIterationOid == null || sourceIterationOid.isBlank()
                || targetIterationOid == null || targetIterationOid.isBlank()) {
            return;
        }
        String operator = (user == null || user.isBlank()) ? UserContext.get() : user;
        int bomRows = 0;
        try {
            copyClsIba(sourceIterationOid, targetIterationOid, clsOid, operator);
            bomRows = copyBomStructure(sourceIterationOid, targetIterationOid, operator);
            int docLinks = copyPartDocLinks(sourceIterationOid, targetIterationOid, operator);
            int engLinks = copyEngDocLinks(sourceIterationOid, targetIterationOid, operator);
            log.info("版本数据复制完成: {} -> {}, BOM 行={}, 关联文档={}, 工程数据关联={}, 操作人={}",
                    sourceIterationOid, targetIterationOid, bomRows, docLinks, engLinks, operator);
        } catch (Exception e) {
            // 复制失败不能悄悄放过：新版本会带着残缺的结构继续走审批，比直接报错更难查
            log.error("版本数据复制失败: {} -> {}, 已复制 BOM 行={}", sourceIterationOid, targetIterationOid, bomRows, e);
            throw e;
        }
    }

    /**
     * 清掉某个版本上的版本级关联数据（撤销检出时用）。
     *
     * <p>关联文档、工程数据关联、分类 IBA 三张表<b>都没有外键</b>指向零件迭代，
     * 删除迭代不会级联，不清就会留下指向已不存在版本的孤儿行。BOM 行由调用方按老路径清理
     * （它有外键级联）。
     *
     * @param iterationOid 被删的迭代 oid
     * @param clsOid       部件的分类 oid（分类 IBA 按「实体+分类」存；空则跳过）
     */
    public void deleteVersionLinks(String iterationOid, String clsOid) {
        if (iterationOid == null || iterationOid.isBlank()) {
            return;
        }
        List<PartDescribeLink> describes = partDescribeLinkMapper.selectByPartIterationOid(iterationOid);
        if (describes != null) {
            for (PartDescribeLink link : describes) {
                partDescribeLinkMapper.deleteByOid(link.getOid());
            }
        }
        List<PartReferenceLink> references = partReferenceLinkMapper.selectByPartIterationOid(iterationOid);
        if (references != null) {
            for (PartReferenceLink link : references) {
                partReferenceLinkMapper.deleteByOid(link.getOid());
            }
        }
        List<EngDocPartLink> engLinks = engDocPartLinkMapper.selectByPartIterationOid(iterationOid);
        if (engLinks != null) {
            for (EngDocPartLink link : engLinks) {
                engDocPartLinkMapper.deleteByOid(link.getOid());
            }
        }
        // 分类 IBA（2026-11-28 实测漏清）：检出时被克隆到新迭代，撤销时若不清就成孤儿
        if (clsOid != null && !clsOid.isBlank()) {
            clsIbaDataService.deleteByEntity(iterationOid, clsOid);
        }
        log.info("清理版本级关联数据: iteration={}, 关联文档={}, 工程数据关联={}",
                iterationOid, describes == null ? 0 : describes.size(), engLinks == null ? 0 : engLinks.size());
    }

    // ==================== 分类 IBA ====================

    /** 分类属性值按迭代 oid 存，新版本要单独复制一份，否则「基本属性」里的分类字段全空 */
    private void copyClsIba(String sourceIterationOid, String targetIterationOid,
                            String clsOid, String user) {
        if (clsOid == null || clsOid.isBlank()) {
            return;
        }
        Map<String, Object> values = clsIbaDataService.getValues(sourceIterationOid, clsOid);
        if (values == null || values.isEmpty()) {
            return;
        }
        clsIbaDataService.saveValues(targetIterationOid, clsOid, values);
    }

    // ==================== BOM 结构（含局部替代 / 成组替代） ====================

    private int copyBomStructure(String sourceIterationOid, String targetIterationOid, String user) {
        List<BomLinks> sourceLinks = bomLinksMapper.selectByParentIterationOid(sourceIterationOid);
        if (sourceLinks == null || sourceLinks.isEmpty()) {
            return 0;
        }
        // 先一条批量查询问出「哪些行设了替代」：绝大多数行没有，逐行取明细纯属浪费
        Set<String> linksWithSubstitutes = linksWithSubstitutes(sourceLinks);
        // 旧行 oid → 新行 oid：成组替代的原料侧成员要按它改指到新行上
        Map<String, String> linkOidMap = new HashMap<>();
        int copiedSubstitutes = 0;
        for (BomLinks source : sourceLinks) {
            BomLinks copy = new BomLinks();
            copy.setOid(UUID.randomUUID().toString());
            copy.setCode(source.getCode());
            copy.setName(source.getName());
            copy.setDescription(source.getDescription());
            copy.setParentIterationOid(targetIterationOid);
            copy.setChildPartOid(source.getChildPartOid());
            copy.setChildIterationOid(source.getChildIterationOid());
            copy.setResolvedIterationOid(source.getResolvedIterationOid());
            copy.setQuantity(source.getQuantity());
            copy.setUnit(source.getUnit());
            copy.setLineNumber(source.getLineNumber());
            copy.setUnitCost(source.getUnitCost());
            copy.setTenantOid(source.getTenantOid());
            copy.setCreator(user);
            copy.setUpdater(user);
            copy.setCreatedAt(LocalDateTime.now());
            copy.setUpdatedAt(LocalDateTime.now());
            bomLinksMapper.insert(copy);
            linkOidMap.put(source.getOid(), copy.getOid());
            if (linksWithSubstitutes.contains(source.getOid())) {
                copiedSubstitutes += copySubstituteLinks(source, copy, user);
            }
        }
        int copiedGroups = copySubstituteGroups(sourceIterationOid, targetIterationOid, linkOidMap, user);
        log.info("复制 BOM 结构: {} -> {}, 行={}, 局部替代={}, 成组替代={}",
                sourceIterationOid, targetIterationOid, sourceLinks.size(), copiedSubstitutes, copiedGroups);
        return sourceLinks.size();
    }

    /** 先批量问出「哪些 BOM 行设了局部替代」（一条 SQL；没有替代的行不用再查明细） */
    private Set<String> linksWithSubstitutes(List<BomLinks> links) {
        List<String> oids = new ArrayList<>();
        for (BomLinks link : links) {
            if (link.getOid() != null && !link.getOid().isEmpty()) {
                oids.add(link.getOid());
            }
        }
        if (oids.isEmpty()) {
            return Collections.emptySet();
        }
        Set<String> result = new HashSet<>();
        for (Map<String, Object> row : bomSubstituteLinkMapper.countByBomLinkOids(String.join(",", oids))) {
            Object linkOid = row.get("bomLinkOid");
            if (linkOid != null) {
                result.add(String.valueOf(linkOid).trim());
            }
        }
        return result;
    }

    /** 把一条 BOM 行的局部替代复制到它的新行上（只换挂载点与新 oid，两端零件与参数原样保留） */
    private int copySubstituteLinks(BomLinks source, BomLinks target, String user) {
        List<BomSubstituteVO> substitutes = bomSubstituteLinkMapper.selectVoByBomLinkOid(source.getOid());
        LocalDateTime now = LocalDateTime.now();
        for (BomSubstituteVO vo : substitutes) {
            BomSubstituteLink copy = new BomSubstituteLink();
            copy.setOid(UUID.randomUUID().toString());
            copy.setBomLinkOid(target.getOid());
            copy.setSourcePartOid(target.getChildPartOid());
            copy.setSubstitutePartOid(vo.getSubstitutePartOid());
            copy.setSubstituteType(vo.getSubstituteType());
            copy.setSubstituteQuantity(vo.getSubstituteQuantity());
            copy.setSubstituteUnit(vo.getSubstituteUnit());
            copy.setPriority(vo.getPriority());
            copy.setEnabled(vo.getEnabled() != null ? vo.getEnabled() : Boolean.TRUE);
            copy.setDescription(vo.getDescription());
            copy.setCreator(user);
            copy.setUpdater(user);
            copy.setCreatedAt(now);
            copy.setUpdatedAt(now);
            bomSubstituteLinkMapper.insert(copy);
        }
        return substitutes.size();
    }

    /**
     * 把源迭代上的成组替代复制到新迭代：组头重挂新迭代、原料侧成员重指新 BOM 行。
     *
     * <p>原料侧有任意一行没能映射到新行时整组跳过 —— 只剩一半原料侧的成组替代，
     * 会让「必须整组替换」的约束失效，比没有更危险。
     */
    private int copySubstituteGroups(String sourceIterationOid, String targetIterationOid,
                                     Map<String, String> linkOidMap, String user) {
        List<BomSubstituteGroupVO> groups = bomSubstituteGroupMapper.selectVoByParentIterationOid(sourceIterationOid);
        if (groups == null || groups.isEmpty()) {
            return 0;
        }
        List<String> groupOids = new ArrayList<>(groups.size());
        for (BomSubstituteGroupVO group : groups) {
            groupOids.add(group.getOid());
        }
        List<BomSubstituteGroupVO.MemberVO> members =
                bomSubstituteGroupMapper.selectMembersByGroupOids(String.join(",", groupOids));
        Map<String, List<BomSubstituteGroupVO.MemberVO>> byGroup = new HashMap<>();
        if (members != null) {
            for (BomSubstituteGroupVO.MemberVO m : members) {
                byGroup.computeIfAbsent(m.getGroupOid(), k -> new ArrayList<>()).add(m);
            }
        }

        LocalDateTime now = LocalDateTime.now();
        int copied = 0;
        for (BomSubstituteGroupVO group : groups) {
            List<BomSubstituteGroupVO.MemberVO> list =
                    byGroup.getOrDefault(group.getOid(), new ArrayList<>());
            // 原料侧成员 oid → 复制出来的新成员该指哪一行
            Map<String, String> memberNewLinkOid = new HashMap<>();
            boolean complete = true;
            for (BomSubstituteGroupVO.MemberVO m : list) {
                if (!"SOURCE".equalsIgnoreCase(m.getMemberSide())) {
                    continue;
                }
                String newLinkOid = linkOidMap.get(m.getBomLinkOid());
                if (newLinkOid == null) {
                    complete = false;
                    break;
                }
                memberNewLinkOid.put(m.getOid(), newLinkOid);
            }
            if (list.isEmpty()) {
                // 0 成员组是脏数据：复制出去只会多一份空组，顺手跳过并留日志
                log.warn("复制成组替代: 组 {} 没有任何成员，跳过复制", group.getOid());
                continue;
            }
            if (!complete) {
                log.warn("复制成组替代: 组 {} 有原料侧行未随版本复制，整组跳过", group.getOid());
                continue;
            }

            BomSubstituteGroup groupCopy = new BomSubstituteGroup();
            groupCopy.setOid(UUID.randomUUID().toString());
            groupCopy.setCode(group.getCode());
            groupCopy.setName(group.getName());
            groupCopy.setDescription(group.getDescription());
            groupCopy.setParentIterationOid(targetIterationOid);
            // 状态照抄：升版是「把这一版原样带走」，不该顺手把已批准改成草稿
            groupCopy.setStatus(group.getStatus());
            groupCopy.setAtomicReplace(group.getAtomicReplace());
            groupCopy.setEnabled(group.getEnabled());
            groupCopy.setCreator(user);
            groupCopy.setUpdater(user);
            groupCopy.setCreatedAt(now);
            groupCopy.setUpdatedAt(now);
            bomSubstituteGroupMapper.insertGroup(groupCopy);

            for (BomSubstituteGroupVO.MemberVO m : list) {
                BomSubstituteGroupMember memberCopy = new BomSubstituteGroupMember();
                memberCopy.setOid(UUID.randomUUID().toString());
                memberCopy.setGroupOid(groupCopy.getOid());
                memberCopy.setMemberSide(m.getMemberSide());
                memberCopy.setBomLinkOid("SOURCE".equalsIgnoreCase(m.getMemberSide())
                        ? memberNewLinkOid.get(m.getOid()) : null);
                memberCopy.setPartOid(m.getPartOid());
                memberCopy.setQuantity(m.getQuantity());
                memberCopy.setUnit(m.getUnit());
                memberCopy.setSortOrder(m.getSortOrder());
                memberCopy.setCreator(user);
                memberCopy.setUpdater(user);
                memberCopy.setCreatedAt(now);
                memberCopy.setUpdatedAt(now);
                bomSubstituteGroupMapper.insertMember(memberCopy);
            }
            copied++;
        }
        return copied;
    }

    // ==================== 关联文档（DESCRIBES / REFERENCE） ====================

    /** 关联文档挂零件版本上；文档侧 oid 原样保留（文档本身有独立版本，不随零件升版）。 */
    private int copyPartDocLinks(String sourceIterationOid, String targetIterationOid, String user) {
        int count = 0;
        LocalDateTime now = LocalDateTime.now();
        List<PartDescribeLink> describes = partDescribeLinkMapper.selectByPartIterationOid(sourceIterationOid);
        if (describes != null) {
            for (PartDescribeLink source : describes) {
                PartDescribeLink copy = new PartDescribeLink();
                copy.setOid(UUID.randomUUID().toString());
                copy.setPartIterationOid(targetIterationOid);
                copy.setDocMasterOid(source.getDocMasterOid());
                copy.setDocIterationOid(source.getDocIterationOid());
                copy.setResolvedIterationOid(source.getResolvedIterationOid());
                copy.setCategory(source.getCategory());
                copy.setTenantOid(source.getTenantOid());
                copy.setCreator(user);
                copy.setUpdater(user);
                copy.setCreatedAt(now);
                copy.setUpdatedAt(now);
                partDescribeLinkMapper.insert(copy);
                count++;
            }
        }
        List<PartReferenceLink> references = partReferenceLinkMapper.selectByPartIterationOid(sourceIterationOid);
        if (references != null) {
            for (PartReferenceLink source : references) {
                PartReferenceLink copy = new PartReferenceLink();
                copy.setOid(UUID.randomUUID().toString());
                copy.setPartIterationOid(targetIterationOid);
                copy.setDocMasterOid(source.getDocMasterOid());
                copy.setDocIterationOid(source.getDocIterationOid());
                copy.setResolvedIterationOid(source.getResolvedIterationOid());
                copy.setCategory(source.getCategory());
                copy.setTenantOid(source.getTenantOid());
                copy.setCreator(user);
                copy.setUpdater(user);
                copy.setCreatedAt(now);
                copy.setUpdatedAt(now);
                partReferenceLinkMapper.insert(copy);
                count++;
            }
        }
        return count;
    }

    // ==================== 工程数据关联（CAD 描述 → 工程数据） ====================

    /** 工程数据关联同样是「零件版本 ↔ 工程数据版本」，升版后不复制就会看不到图纸/数模。 */
    private int copyEngDocLinks(String sourceIterationOid, String targetIterationOid, String user) {
        List<EngDocPartLink> sources = engDocPartLinkMapper.selectByPartIterationOid(sourceIterationOid);
        if (sources == null || sources.isEmpty()) {
            return 0;
        }
        LocalDateTime now = LocalDateTime.now();
        for (EngDocPartLink source : sources) {
            EngDocPartLink copy = new EngDocPartLink();
            copy.setOid(UUID.randomUUID().toString());
            copy.setEngDocumentOid(source.getEngDocumentOid());
            copy.setEngDocIterationOid(source.getEngDocIterationOid());
            copy.setPartIterationOid(targetIterationOid);
            copy.setAssocType(source.getAssocType());
            copy.setLinkType(source.getLinkType());
            copy.setBuildStructure(source.isBuildStructure());
            copy.setBuildAttribute(source.isBuildAttribute());
            copy.setBuildRepresentation(source.isBuildRepresentation());
            copy.setAssocSource(source.getAssocSource() != null ? source.getAssocSource() : "MANUAL");
            copy.setPrimary(source.isPrimary());
            copy.setSortOrder(source.getSortOrder());
            copy.setTenantOid(source.getTenantOid());
            copy.setCreator(user);
            copy.setUpdater(user);
            copy.setCreatedAt(now);
            copy.setUpdatedAt(now);
            engDocPartLinkMapper.insert(copy);
        }
        return sources.size();
    }
}
