"""Optional projection of a function and its same-owner dependencies."""
def record(fields):
    return dict(type='object',properties=fields,required=list(fields),additionalProperties=False)


NUMBER={'type':'integer'}
TEXT={'type':'string'}
MEMBER=record(dict(name=TEXT,kind=TEXT,line=NUMBER,definition=TEXT))
FUNCTION_CONTEXT=record(dict(start_line=NUMBER,end_line=NUMBER,body=TEXT,body_truncated={'type':'boolean'},
                             members=dict(type='array',items=MEMBER),omitted_members=NUMBER,omitted_usages=NUMBER))
