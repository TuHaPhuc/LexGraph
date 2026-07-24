# Hướng Dẫn Visualize GraphML File

## File GraphML vừa tạo
`C:\Users\tuhap\project_work\GraphRAG_Finetuned\leagal_graph_rag\outputs\legal_kg_20260117_104504.graphml`

## Option 1: Gephi (Recommended - Best for large graphs)

### Bước 1: Download Gephi
- Website: https://gephi.org/
- Download: Gephi 0.10.1 (latest stable)
- Cài đặt: Extract và chạy `gephi.exe`

### Bước 2: Import GraphML
1. Mở Gephi
2. **File → Open** → chọn file `legal_kg_20260117_104504.graphml`
3. Import settings:
   - Graph Type: **Undirected** (hoặc Directed tùy preference)
   - Append to existing workspace: **No** (new workspace)
4. Click **OK**

### Bước 3: Layout & Visualize
1. **Layout panel** (bên trái):
   - Chọn layout: **ForceAtlas 2** (good for legal graphs)
   - Click **Run** → đợi graph stabilize
   - Click **Stop** khi graph đã spread out nicely
   
2. **Appearance panel** (bên trái):
   - **Nodes → Color**:
     - Partition by: `type` (entity type)
     - Apply palette → mỗi loại entity có màu khác
   - **Nodes → Size**:
     - Ranking by: `degree` (số connections)
     - Min size: 10, Max size: 50
   
3. **Preview panel** (top tabs):
   - Click **Preview**
   - Adjust settings:
     - Show node labels: ✓
     - Font size: 10-12
     - Edge thickness: 1-2
   - Click **Refresh** để xem preview
   - Click **Export** để save as PNG/PDF

### Bước 4: Filter & Analyze
1. **Filters panel** (bên phải):
   - Topology → Degree Range
   - Drag to **Queries** panel
   - Set min degree = 2 (chỉ show nodes có ít nhất 2 connections)
   - Click **Filter** để apply

2. **Statistics panel** (bên phải):
   - Run: **Average Degree**
   - Run: **Network Diameter**
   - Run: **Modularity** (detect communities)
   - Results sẽ xuất hiện trong Results panel

---

## Option 2: Cytoscape (Good for biological-style networks)

### Download & Install
- Website: https://cytoscape.org/
- Download Cytoscape 3.10+
- Cài đặt và chạy

### Import GraphML
1. **File → Import → Network from File**
2. Chọn `legal_kg_20260117_104504.graphml`
3. Click **OK**

### Visualize
1. **Layout → Prefuse Force Directed Layout**
2. **Style panel**:
   - Node color: Map to `type` column
   - Node size: Map to `degree` column
   - Label: Map to `name` column

---

## Option 3: NetworkX + Matplotlib (Python code)

### Script để view nhanh

```python
import networkx as nx
import matplotlib.pyplot as plt

# Load graph
G = nx.read_graphml('outputs/legal_kg_20260117_104504.graphml')

# Print stats
print(f"Nodes: {G.number_of_nodes()}")
print(f"Edges: {G.number_of_edges()}")
print(f"Density: {nx.density(G):.4f}")

# Simple visualization (chỉ show 100 nodes đầu nếu graph lớn)
if G.number_of_nodes() > 100:
    # Get subgraph with highest degree nodes
    top_nodes = sorted(G.degree, key=lambda x: x[1], reverse=True)[:100]
    H = G.subgraph([n[0] for n in top_nodes])
else:
    H = G

# Plot
plt.figure(figsize=(20, 20))
pos = nx.spring_layout(H, k=0.5, iterations=50)

# Draw
nx.draw_networkx_nodes(H, pos, node_size=100, node_color='lightblue', alpha=0.7)
nx.draw_networkx_edges(H, pos, alpha=0.3, width=0.5)
nx.draw_networkx_labels(H, pos, font_size=8)

plt.axis('off')
plt.tight_layout()
plt.savefig('outputs/graph_preview.png', dpi=300, bbox_inches='tight')
plt.show()

print("Saved to outputs/graph_preview.png")
```

**Chạy script:**
```bash
cd C:\Users\tuhap\project_work\GraphRAG_Finetuned\leagal_graph_rag
conda activate legal_kg
python -c "exec(open('view_graph.py').read())"
```

---

## Option 4: Online Viewers (Quick preview)

### GraphML Viewer Online
1. Website: https://graphonline.ru/en/
2. **Open graph → Import → GraphML format**
3. Paste nội dung file GraphML
4. Click **Visualize**

**Hoặc:**
- https://gephi.org/gephi-lite/ (Gephi web version - beta)

---

## Recommendation

**Cho 948 entities + 766 relationships:**
- ✅ **Gephi** - Best choice (powerful, fast, many layouts)
- ✅ **Cytoscape** - Good alternative (more biology-focused)
- ⚠️ **NetworkX + Matplotlib** - Only for small subgraphs (slow for large graphs)
- ⚠️ **Online viewers** - May timeout with large files

### Quick Start với Gephi:
1. Download Gephi → Extract → Run
2. File → Open → chọn GraphML file
3. Layout → ForceAtlas 2 → Run
4. Done!

---

## Sample Statistics của Graph này

```
Total Nodes: 948 entities
Total Edges: 766 relationships
Avg Degree: ~1.6 connections per entity
Density: Low (sparse graph - typical for legal documents)

Entity Types Distribution:
- CA_NHAN: ~150
- TO_CHUC: ~100
- QUYEN: ~120
- NGHIA_VU: ~100
- HANH_VI_VI_PHAM: ~80
- ... (18 types total)

Relationship Types:
- THUC_HIEN: ~200
- CO_QUYEN: ~150
- CO_NGHIA_VU: ~100
- THAM_CHIEU: 87
- ... (25 types total)
```
