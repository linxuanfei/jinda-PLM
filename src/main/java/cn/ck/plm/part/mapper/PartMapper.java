/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.part.mapper;

import cn.ck.plm.part.entity.Part;
import org.apache.ibatis.annotations.Param;

import java.util.List;

/**
 * Part 主对象数据访问接口，定义数据库无关的持久化契约。
 */
public interface PartMapper {

    int insert(Part part);

    int update(Part part);

    int deleteByOid(String oid);

    Part selectByOid(String oid);

    List<Part> selectByContainerOid(String containerOid);

    /** 按所属容器 + 关键字（名称/编码）模糊查询，keyword 为空时返回容器下全部 */
    List<Part> selectByContainerAndKeyword(@Param("containerOid") String containerOid, @Param("keyword") String keyword);

    /** 按所属容器 + 阶段查询 */
    List<Part> selectByContainerAndStage(String containerOid, String stageOid);

    /** 按文件夹查询 */
    List<Part> selectByFolderOid(String folderOid);

    /** 按分类查询 */
    List<Part> selectByClassificationOid(String classificationOid);

    /** 统计绑定了指定分类的零组件数量 */
    int countByClassificationOid(@Param("classificationOid") String classificationOid);

    /** 按编号统计（租户内料号查重，2026-11-28 BUG-2） */
    int countByNumber(@Param("number") String number, @Param("tenantOid") String tenantOid);

    /**
     * 零件库清单：按类型集合 + 关键字（名称/编号模糊）查询，租户内。
     *
     * <p>企业资源「连接器料号 / 线束料号」页签使用：连接器=PART 一类，
     * 线束=12 个软类型。typeCodes 为空时不做类型过滤。
     */
    List<Part> selectByTypeCodesAndKeyword(@Param("typeCodes") List<String> typeCodes,
                                           @Param("keyword") String keyword,
                                           @Param("tenantOid") String tenantOid);

    List<Part> selectAll();
}
