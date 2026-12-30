"""Bounded-memory iteration over a top-level JSON array of audit records."""
import json

def iter_array(path,chunk_size=1024*1024):
    decoder=json.JSONDecoder()
    with path.open(encoding='utf8') as stream:
        buffer='';position=0;started=False;ended=False;eof=False;expect_value=True;first=True
        while True:
            if position>=len(buffer) and not eof:
                buffer=stream.read(chunk_size);position=0;eof=not buffer
            while position<len(buffer) and buffer[position].isspace():position+=1
            if position>=len(buffer):
                if eof:break
                continue
            if not started:
                if buffer[position]!='[':raise ValueError('Expected JSON array')
                started=True;position+=1;continue
            if ended:
                raise ValueError('Trailing content after JSON array')
            char=buffer[position]
            if char==']':
                if expect_value and not first:raise ValueError('Trailing comma')
                ended=True;position+=1;continue
            if not expect_value:
                if char!=',':raise ValueError('Expected comma')
                position+=1;expect_value=True;continue
            try:
                value,end=decoder.raw_decode(buffer,position)
            except json.JSONDecodeError:
                if eof:raise
                remaining=buffer[position:];more=stream.read(chunk_size)
                buffer=remaining+more;position=0;eof=not more;continue
            if not eof and (end==len(buffer) or buffer[end] not in ' \t\r\n,]'):
                remaining=buffer[position:];more=stream.read(chunk_size)
                buffer=remaining+more;position=0;eof=not more;continue
            yield value
            position=end;expect_value=False;first=False
        if not started or not ended:raise ValueError('Truncated JSON array')
