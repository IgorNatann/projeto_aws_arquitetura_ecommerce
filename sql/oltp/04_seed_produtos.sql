-- OLTP (RDS PostgreSQL) - Passo 4: carga de produtos (30 registros).
-- Inconsistencias propositais para a camada Silver: categorias com caixa e acentuacao variadas.
-- Atencao: carga nao idempotente; execute uma unica vez por banco.
SET search_path TO rds_erp_ecommerce;

INSERT INTO erp_it_prod (ds_prod, cd_categ, ds_categ, vl_preco, vl_custo, qt_estq, cd_sku, dt_cad, st_ativo) VALUES
('Smartphone Galaxy S24 Ultra 256GB', 'ELET', 'Eletrônicos', 6999.00, 4500.00, 150, 'SKU-ELET-001', '2023-01-15', 1),
('Notebook Dell Inspiron 15 16GB', 'ELET', 'Eletrônicos', 4299.00, 2800.00, 80, 'SKU-ELET-002', '2023-01-15', 1),
('Fone Bluetooth JBL Tune 520BT', 'ELET', 'eletronicos', 249.90, 120.00, 500, 'SKU-ELET-003', '2023-02-15', 1), -- categoria lowercase
('Smart TV LG 55" 4K', 'ELET', 'ELETRÔNICOS', 3199.00, 2100.00, 60, 'SKU-ELET-004', '2023-01-01', 1), -- categoria uppercase
('Câmera Canon EOS R50', 'ELET', 'Eletrônicos', 5499.00, 3600.00, 30, 'SKU-ELET-005', '2023-01-01', 1),
('Camiseta Basica Algodão P', 'MODA', 'Moda', 49.90, 15.00, 1000, 'SKU-MODA-001', '2023-03-01', 1),
('Calca Jeans Slim Fit 42', 'MODA', 'moda', 159.90, 55.00, 400, 'SKU-MODA-002', '2023-03-01', 1), -- categoria lowercase
('Tênis Nike Air Max 90', 'MODA', 'Moda', 799.90, 350.00, 200, 'SKU-MODA-003', '2023-02-01', 1),
('Jaqueta Couro Sintético M', 'MODA', 'Moda', 299.90, 120.00, 150, 'SKU-MODA-004', '2023-03-01', 1),
('Relógio Casio Digital Vintage', 'MODA', 'Moda', 189.90, 70.00, 300, 'SKU-MODA-005', '2023-01-01', 1),
('Geladeira Brastemp Frost Free 375L', 'ELED', 'Eletrodomésticos', 3299.00, 2200.00, 40, 'SKU-ELED-001', '2023-01-15', 1),
('Lavadora de Roupa Electrolux 12kg', 'ELED', 'eletrodomesticos', 2199.00, 1600.00, 50, 'SKU-ELED-002', '2023-02-10', 1), -- sem acento!
('Aspirador Robô iRobot Roomba', 'ELED', 'Eletrodomésticos', 2499.00, 1600.00, 50, 'SKU-ELED-003', '2023-01-01', 1),
('Micro-ondas Panasonic 32L', 'ELED', 'Eletrodomésticos', 699.00, 350.00, 100, 'SKU-ELED-004', '2023-02-01', 1),
('Cafeteira Nespresso Vertuo', 'ELED', 'Eletrodomésticos', 899.00, 450.00, 120, 'SKU-ELED-005', '2023-05-01', 1),
('Livro - O Poder do Hábito', 'LIVR', 'Livros', 39.90, 12.00, 800, 'SKU-LIVR-001', '2023-01-01', 1),
('Livro - Python para Análise de Dados', 'LIVR', 'livros', 99.90, 30.00, 300, 'SKU-LIVR-002', '2023-01-01', 1), -- categoria lowercase
('Livro - Clean Code', 'LIVR', 'Livros', 79.90, 25.00, 250, 'SKU-LIVR-003', '2023-02-01', 1),
('Kindle Paperwhite 16GB', 'LIVR', 'Livros', 599.90, 350.00, 100, 'SKU-LIVR-004', '2023-03-01', 1),
('Livro - Engenharia de Dados', 'LIVR', 'Livros', 94.90, 32.00, 200, 'SKU-LIVR-005', '2023-01-01', 1),
('Whey Protein Isolado 900g', 'SAUD', 'Saúde', 149.90, 60.00, 400, 'SKU-SAUD-001', '2023-01-01', 1),
('Creatina Monohidratada 300g', 'SAUD', 'Saúde', 89.90, 30.00, 500, 'SKU-SAUD-002', '2023-02-01', 1),
('Vitamina D3 2000UI 60 caps', 'SAUD', 'Saúde', 34.90, 10.00, 1000, 'SKU-SAUD-003', '2023-01-01', 1),
('Colchão Ortobom Queen', 'CASA', 'Casa e Decoração', 1899.90, 900.00, 25, 'SKU-CASA-001', '2023-01-01', 1),
('Jogo de Panelas Tramontina 10pc', 'CASA', 'casa e decoração', 1099.00, 500.00, 100, 'SKU-CASA-002', '2023-01-01', 1), -- categoria lowercase
('Luminária LED de Mesa', 'CASA', 'Casa e Decoração', 129.90, 40.00, 250, 'SKU-CASA-003', '2023-02-01', 1),
('Cadeira Gamer ThunderX3', 'CASA', 'Casa e Decoracao', 1299.90, 650.00, 60, 'SKU-CASA-004', '2023-04-01', 1), -- sem acento!
('Bicicleta Caloi Aro 29', 'ESPT', 'Esportes', 1599.90, 850.00, 45, 'SKU-ESPT-001', '2023-01-01', 1),
('Esteira Elétrica Movement', 'ESPT', 'esportes', 2799.00, 1500.00, 20, 'SKU-ESPT-002', '2023-05-01', 1), -- categoria lowercase
('Kit Halteres Emborrachados 20kg', 'ESPT', 'Esportes', 199.90, 80.00, 200, 'SKU-ESPT-003', '2023-02-01', 1);
