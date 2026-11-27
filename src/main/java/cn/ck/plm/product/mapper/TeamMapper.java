/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.product.mapper;

import cn.ck.plm.product.entity.Team;

import java.util.List;

/**
 * 团队数据访问接口。
 */
public interface TeamMapper {

    int insert(Team team);

    int update(Team team);

    int deleteByOid(String oid);

    Team selectByOid(String oid);

    Team selectByCode(String code);

    List<Team> selectAll();

    int existsByCode(String code);
}
