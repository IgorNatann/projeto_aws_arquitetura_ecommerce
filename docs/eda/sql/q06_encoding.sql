SELECT ds_categ, to_hex(to_utf8(ds_categ)) AS hx, length(ds_categ) AS len FROM erp_it_prod WHERE ds_categ LIKE 'Sa%' OR ds_categ LIKE 'ELETR%' LIMIT 3
