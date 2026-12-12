"""Loose localization formats. Copy structural fields and validate on export."""
import copy
import re
import struct
import language_inspector
from pathlib import Path
from xml.etree import ElementTree as ET

BETHESDA={'.strings','.dlstrings','.ilstrings'}
TEXT={'.ass','.ssa','.lang','.properties','.resx','.xlf','.xliff'}
BINARY=BETHESDA|{'.mo'}


def scan_candidate(relative):
    path=Path(relative)
    suffix=path.suffix.lower()
    if suffix in BETHESDA:
        return bool(re.search(r'_(?:en(?:[-_]us|[-_]gb)?|english)$',path.stem,re.I))
    if suffix in {'.lang','.properties'}:
        return bool(re.search(r'(?:^|[._-])(?:en(?:[-_]us|[-_]gb)?|english)(?:$|[._-])',path.stem,re.I))
    if suffix=='.mo':
        return any(re.fullmatch(r'en(?:[-_].+)?|english',part,re.I) for part in path.parts[:-1])
    return suffix in TEXT


def ass_fields(text):
    section=''
    columns=[]
    for index,line in enumerate(text.splitlines(keepends=True)):
        body=line.rstrip('\r\n')
        heading=re.fullmatch(r'\s*\[([^\]]+)\]\s*',body)
        if heading:
            section=heading[1].casefold()
            columns=[]
        elif section=='events':
            if body.casefold().startswith('format:'):
                columns=[field.strip().casefold() for field in body.split(':',1)[1].split(',')]
            elif body.casefold().startswith('dialogue:') and len(columns)>=3 and columns[-1]=='text' and {'start','end'}<=set(columns):
                positions=[match.end() for match in re.finditer(',',body)]
                if len(positions)>=len(columns)-1:
                    begin=positions[len(columns)-2]
                    if not re.search(r'\\p\s*[1-9]',body[begin:]):
                        yield index,begin,len(body),body[begin:],'Subtitle; ASS/SSA'


def key_fields(text,suffix):
    continuation=False
    for index,line in enumerate(text.splitlines(keepends=True)):
        body=line.rstrip('\r\n')
        if suffix=='.properties':
            previous=continuation
            continuation=bool((len(body)-len(body.rstrip('\\')))%2)
            if previous or continuation:
                continue
        match=re.fullmatch(r'[ \t]*([A-Za-z0-9_][A-Za-z0-9_.-]*)[ \t]*[=:][ \t]*(.*)',body)
        if match:
            yield index,match.start(2),match.end(2),match[2],match[1]


def target_tag(source):
    return source.tag[:-len('source')]+'target'


def xml_nodes(root,suffix):
    local=lambda node: node.tag.rsplit('}',1)[-1] if isinstance(node.tag,str) else ''
    if suffix=='.resx':
        if local(root)!='root': raise ValueError('Invalid RESX root')
        for item in root:
            values=[n for n in item if local(n)=='value']
            if local(item)=='data' and item.get('name') and not item.get('type') and not item.get('mimetype') and len(values)==1 and not len(values[0]):
                yield item.get('name'),values[0],values[0]
    else:
        if local(root)!='xliff' or root.get('version') not in {'1.2','2.0','2.1'}:
            raise ValueError('Expected XLIFF 1.2, 2.0 or 2.1')
        def visit(node,unit=''):
            tag=local(node)
            language=node.get('trgLang') or node.get('target-language')
            if node.get('translate')=='no' or (language and language.casefold().split('-')[0]!='ar'):
                return
            if tag in {'unit','trans-unit'}: unit=node.get('id',unit)
            if tag in {'segment','trans-unit'}:
                source=[n for n in node if local(n)=='source']
                target=[n for n in node if local(n)=='target']
                if len(source)==1 and len(target)<=1 and not len(source[0]) and (not target or not len(target[0])):
                    language=target[0].get('{http://www.w3.org/XML/1998/namespace}lang','ar') if target else 'ar'
                    if language.casefold().split('-')[0]=='ar':
                        yield (unit+':'+node.get('id','')),source[0],target[0] if target else node
                return
            for child in node: yield from visit(child,unit)
        yield from visit(root)


def extract_text(rel,text,encoding,raw):
    import core
    suffix=Path(rel).suffix.lower()
    if suffix in {'.resx','.xlf','.xliff'}:
        if re.search(r'<!\s*(?:DOCTYPE|ENTITY)',text,re.I): raise ValueError('XML directives are unsupported')
        try:
            root=ET.fromstring(text,parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True,insert_pis=True)))
        except ET.ParseError as exc:
            raise ValueError('Invalid localization XML') from exc
        nodes=list(xml_nodes(root,suffix))
        entries=[core.entry(rel,[i,key],source.text,key,
                    (target.text or '') if target is not source and target.tag==target_tag(source) else '')
                 for i,(key,source,target) in enumerate(nodes) if core.candidate(source.text or '')]
        return core.Document(rel,'extra_xml',core.digest(raw),entries,root,{'suffix':suffix,'encoding':encoding})
    fields=list(ass_fields(text) if suffix in {'.ass','.ssa'} else key_fields(text,suffix))
    entries=[core.entry(rel,[i],source,label) for i,(_,_,_,source,label) in enumerate(fields) if core.candidate(source)]
    return core.Document(rel,'extra_lines',core.digest(raw),entries,text.splitlines(keepends=True),{'fields':fields,'encoding':encoding,'suffix':suffix})


def unpack_bethesda(raw,suffix):
    count,pool=struct.unpack_from('<II',raw)
    start=8+count*8
    if len(raw)!=start+pool: raise ValueError('Invalid Bethesda string directory length')
    result=[]
    used=set()
    for index in range(count):
        key,offset=struct.unpack_from('<II',raw,8+index*8)
        pos=start+offset
        if key in used or pos>=len(raw): raise ValueError('Invalid Bethesda string entry')
        used.add(key)
        if suffix=='.strings':
            end=raw.find(b'\0',pos)
            if end<pos: raise ValueError('Unterminated Bethesda string')
        else:
            length=struct.unpack_from('<I',raw,pos)[0]
            pos+=4
            end=pos+length-1
            if length<1 or end>=len(raw) or raw[end]!=0: raise ValueError('Invalid Bethesda string length')
        value=raw[pos:end]
        if b'\0' in value: raise ValueError('Unexpected NUL in Bethesda text')
        result.append((key,value))
    return result


def unpack_mo(raw):
    orders={b'\xde\x12\x04\x95':'<',b'\x95\x04\x12\xde':'>'}
    order=orders.get(raw[:4])
    if order is None: raise ValueError('Invalid GNU MO signature')
    revision,count,a,b=struct.unpack_from(order+'4I',raw,4)
    if revision!=0 or any(t<28 or t+count*8>len(raw) for t in (a,b)): raise ValueError('Unsupported GNU MO header')
    columns=[]
    for table in (a,b):
        cells=[]
        for index in range(count):
            size,offset=struct.unpack_from(order+'II',raw,table+index*8)
            if offset+size>=len(raw) or raw[offset+size]!=0: raise ValueError('Invalid GNU MO string')
            cells.append(raw[offset:offset+size])
        columns.append(cells)
    pairs=list(zip(*columns))
    if columns[0]!=sorted(set(columns[0])): raise ValueError('Unsorted or duplicate GNU MO keys')
    header=dict(pairs).get(b'',b'')
    charset=re.search(rb'charset\s*=\s*([-a-z0-9_]+)',header,re.I)
    if charset and charset[1].lower() not in (b'utf-8',b'utf8'): raise ValueError('GNU MO must use UTF-8')
    return order,pairs


def extract_binary(rel,raw):
    import core
    suffix=Path(rel).suffix.lower()
    try:
        if suffix=='.mo':
            order,rows=unpack_mo(raw)
            entries=[]
            for i,(key,value) in enumerate(rows):
                if not key or b'\0' in key or b'\0' in value: continue
                context,_,base=key.rpartition(b'\x04')
                source=base.decode('utf-8')
                if core.candidate(source):
                    entries.append(core.entry(rel,[i],source,context.decode('utf-8'),value.decode('utf-8') if value!=base else ''))
            meta={'order':order}
        else:
            rows=unpack_bethesda(raw,suffix)
            entries=[]
            for i,(key,value) in enumerate(rows):
                try: source=value.decode('utf-8')
                except UnicodeDecodeError: continue
                if core.candidate(source): entries.append(core.entry(rel,[i,key],source,'Bethesda '+str(key)))
            meta={'suffix':suffix}
    except struct.error as exc:
        raise ValueError('Truncated localization data') from exc
    return core.Document(rel,'extra_mo' if suffix=='.mo' else 'extra_bethesda',core.digest(raw),entries,rows,meta)


def escape_properties(value):
    result=[]
    for char in value:
        if ord(char)>127:
            units=char.encode('utf-16-be')
            result.extend('\\u'+units[i:i+2].hex() for i in range(0,len(units),2))
        else:
            result.append(char)
    if (len(value)-len(value.rstrip('\\')))%2:
        raise ValueError('Target cannot end in an unescaped backslash')
    return ''.join(result)


def render(doc,active):
    if doc.kind=='extra_lines':
        data=list(doc.data)
        for e in active:
            index,start,end,_,_=doc.meta['fields'][e.path[0]]
            if any(ch in e.target for ch in '\r\n\0'): raise ValueError('Target must stay on one physical line')
            target=e.target
            if doc.meta['suffix']=='.properties':
                target=escape_properties(target)
            data[index]=data[index][:start]+target+data[index][end:]
        return language_inspector.encode_text(''.join(data),doc.meta['encoding']),len(active)
    if doc.kind=='extra_xml':
        root=copy.deepcopy(doc.data)
        nodes=list(xml_nodes(root,doc.meta['suffix']))
        parents={child:node for node in root.iter() for child in node}
        for entry in active:
            _,source,target=nodes[entry.path[0]]
            if target is not source and target.tag!=target_tag(source):
                container=target
                position=list(container).index(source)+1
                if position<len(container) and container[position].tag==source.tag[:-len('source')]+'seg-source':
                    position+=1
                target=ET.Element(target_tag(source))
                container.insert(position,target)
            target.text=entry.target
            if doc.meta['suffix']!='.resx':
                if root.get('version')=='1.2':
                    owner=parents[source]
                    while owner is not root and owner.tag.rsplit('}',1)[-1]!='file':
                        owner=parents[owner]
                    if owner is not root and 'target-language' not in owner.attrib:
                        owner.set('target-language','ar')
                elif 'trgLang' not in root.attrib:
                    root.set('trgLang','ar')
        encoding=doc.meta['encoding']
        declaration='utf-8' if encoding=='utf-8-sig' else encoding.split('+')[0]
        xml=ET.tostring(root,encoding='unicode')
        result=language_inspector.encode_text(f'<?xml version="1.0" encoding="{declaration}"?>\n'+xml,encoding)
        try:
            ET.fromstring(result)
        except ET.ParseError as exc:
            raise ValueError('Translation produced invalid localization XML') from exc
        return result,len(active)
    rows=list(doc.data)
    for entry in active:
        i=entry.path[0]
        if '\0' in entry.target: raise ValueError('Target cannot contain NUL')
        rows[i]=(rows[i][0],entry.target.encode('utf-8'))
    pool=bytearray()
    if doc.kind=='extra_bethesda':
        directory=bytearray()
        for key,value in rows:
            directory+=struct.pack('<II',key,len(pool))
            if doc.meta['suffix']!='.strings': pool+=struct.pack('<I',len(value)+1)
            pool+=value+b'\0'
        result=struct.pack('<II',len(rows),len(pool))+directory+pool
        if unpack_bethesda(result,doc.meta['suffix'])!=rows: raise ValueError('Bethesda round-trip mismatch')
    else:
        order=doc.meta['order']
        start=28+len(rows)*16
        directory=bytearray()
        for column in (0,1):
            for pair in rows:
                value=pair[column]
                directory+=struct.pack(order+'II',len(value),start+len(pool))
                pool+=value+b'\0'
        result=struct.pack(order+'7I',0x950412DE,0,len(rows),28,28+len(rows)*8,0,0)+directory+pool
        if unpack_mo(result)[1]!=rows: raise ValueError('GNU MO round-trip mismatch')
    return bytes(result),len(active)
