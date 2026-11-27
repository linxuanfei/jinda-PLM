/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 */

package cn.ck.plm.functional.service.api;

import cn.ck.plm.functional.entity.FunctionalIteration;

import java.util.List;

public interface FunctionalIterationService {

    FunctionalIteration create(FunctionalIteration iteration);

    FunctionalIteration update(FunctionalIteration iteration);

    void delete(String oid);

    FunctionalIteration findByOid(String oid);

    FunctionalIteration findLatestByMasterOid(String masterOid);

    List<FunctionalIteration> findByMasterOid(String masterOid);
}
