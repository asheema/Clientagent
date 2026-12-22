from pathlib import Path
import hashlib
import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
from app.config import settings

class ProposalIndex:
    """Persistent Chroma index. Sentence-transformer embeddings provide genuine semantic retrieval."""
    def __init__(self):
        Path(settings.chroma_path).mkdir(parents=True,exist_ok=True)
        self.client=chromadb.PersistentClient(path=settings.chroma_path)
        self.embedding=SentenceTransformerEmbeddingFunction(model_name='all-MiniLM-L6-v2')
        self.collection=self.client.get_or_create_collection('proposal_knowledge',embedding_function=self.embedding,metadata={'hnsw:space':'cosine'})
    def chunks(self,text,size=None,overlap=None):
        size=size or settings.chunk_size; overlap=overlap or settings.chunk_overlap
        paras=[p.strip() for p in text.replace('\r','').split('\n') if p.strip()]
        out=[]; cur=''
        for p in paras:
            if len(cur)+len(p)+1>size and cur:
                out.append(cur); cur=cur[-overlap:]+'\n'+p
            else: cur=(cur+'\n'+p).strip()
        if cur: out.append(cur)
        return out
    def add_text(self,doc_id,text,source_type,industry='unknown',filename='upload'):
        chunks=self.chunks(text)
        ids=[]; docs=[]; metas=[]
        for i,ch in enumerate(chunks):
            ident=hashlib.sha1(f'{doc_id}:{i}:{ch}'.encode()).hexdigest()
            ids.append(ident); docs.append(ch); metas.append({'doc_id':doc_id,'source_type':source_type,'industry':industry or 'unknown','filename':filename,'chunk':i})
        if ids: self.collection.upsert(ids=ids,documents=docs,metadatas=metas)
        return len(ids)
    def ingest_directory(self,directory):
        root=Path(directory); root.mkdir(parents=True,exist_ok=True); count=0
        for p in root.glob('*.txt'):
            if p.name.startswith('ADD_SEED_'): continue
            text=p.read_text(encoding='utf-8',errors='ignore')
            industry=p.stem.replace('proposal_','').replace('_',' ').title()
            count+=self.add_text(p.stem,text,'proposal',industry,p.name)
        return count
    def search(self,query,top_k=None,source_type='proposal',industry=None,doc_id=None):
        if not query or not str(query).strip():
            return []

        filters=[{'source_type':source_type}]
        if doc_id:
            filters.append({'doc_id':doc_id})
        if industry and industry.lower() not in ('unknown','not specified'):
            filters.append({'industry':{'$eq':industry}})
        where=filters[0] if len(filters)==1 else {'$and':filters}

        try:
            res=self.collection.query(
                query_texts=[str(query)],
                n_results=top_k or settings.top_k,
                where=where
            )
        except Exception:
            return []

        docs=(res.get('documents') or [[]])[0]
        metas=(res.get('metadatas') or [[]])[0]
        distances=(res.get('distances') or [[]])[0]
        hits=[]
        for i,doc in enumerate(docs):
            if not doc:
                continue
            hits.append({
                'text':doc,
                'metadata':metas[i] if i < len(metas) and metas[i] else {},
                'distance':distances[i] if i < len(distances) else None
            })

        # If strict industry filtering yields no results, retry all proposal
        # references. Industry labels are often derived from filenames and vary.
        if not hits and industry:
            try:
                res=self.collection.query(
                    query_texts=[str(query)],
                    n_results=top_k or settings.top_k,
                    where={'source_type':source_type}
                )
                docs=(res.get('documents') or [[]])[0]
                metas=(res.get('metadatas') or [[]])[0]
                distances=(res.get('distances') or [[]])[0]
                for i,doc in enumerate(docs):
                    if not doc:
                        continue
                    hits.append({
                        'text':doc,
                        'metadata':metas[i] if i < len(metas) and metas[i] else {},
                        'distance':distances[i] if i < len(distances) else None
                    })
            except Exception:
                pass
        return hits

index=ProposalIndex()
