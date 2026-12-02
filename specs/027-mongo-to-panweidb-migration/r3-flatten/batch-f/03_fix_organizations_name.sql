-- 027-R3 批次 F：修复 organizations.name 被 org_name 别名占用的问题。
--
-- 背景（见 README §3）：COLUMN_MAP 曾把 doc.org_name 别名到 name 列，于是 name 列
-- 里存的是机构简称（BOND / BONC），而 doc 里真正的 name（机构全名「BONC 集团总部」）
-- 从未进列；读路径「列覆盖 doc」，前端因此一直显示简称。
--
-- 本脚本把 name 列修正为 doc.name；doc.name 缺失的历史行（早期只写 org_name）
-- 回退到 doc.org_name，保证旧数据显示不退化。org_name 另存到独立列，见 01/02。
--
-- 幂等：用 IS DISTINCT FROM 比对，已修正的行不会被重复更新。

UPDATE public."organizations"
   SET "name" = COALESCE(doc->>'name', doc->>'org_name')
 WHERE "name" IS DISTINCT FROM COALESCE(doc->>'name', doc->>'org_name');
