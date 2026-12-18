"""Contract | defective expression | failing example | control. Never import in adapters."""

from dataclasses import dataclass

DATA = {
    "syntax": """Double a number|x * * 2|3=6|0=0
Round to two decimals|round(x,2|1.234=1.23|0=0
First letter|x[0)|'book'='b'|'z'='z'
Count spaces|x.count(' ') )|'a b'=1|''=0
Sort a list|sorted(x] |[2,1]=[1,2]|[]=[]
Positive integer predicate|x > = 1|0=False|2=True
Empty sequence predicate|len(x) = 0|[]=True|[1]=False
Square each integer|[v*v for v x]|[2]=[4]|[]=[]
Negate boolean|not (x|True=False|False=True
Last two characters|x[-2:|'abcd'='cd'|''=''""",
    "runtime": """Mean of list or zero|sum(x)/len(x)|[]=0|[2,4]=3
Convert decimal text to integer|intt(x)|'13'=13|'0'=0
Strip whitespace|x.trim()|' a '='a'|'a'='a'
Max or zero for empty|max(x)|[]=0|[-3]=-3
Get title or empty string|x['title']|{}=''|{'title':'a'}='a'
Sort unique elements|sorted(sett(x))|[2,2]=[2]|[]=[]
Split comma text|x.split('')|'a,b'=['a','b']|'a'=['a']
Count unique words|len(set(x.split))|'hi hi'=1|''=0
Increment mapping count default zero|x['count']+1|{}=1|{'count':2}=3
List of dictionary keys|list(x.key())|{'a':1}=['a']|{}=[]
Absolute integer|abs[x]|-4=4|0=0
Merge list of strings|''.join(*x)|['a','b']='ab'|['a']='a'
Highest numeric key or None|max(x.keys())|{}=None|{2:1}=2
Sum squares|sum(v*v for v in values)|[2,3]=13|[]=0
Reciprocal or None on zero|1/x|0=None|2=0.5""",
    "logic": """Even predicate|x%2==1|4=True|3=False
Area of square|x+x|3=9|2=4
Seconds to whole minutes|x//100|60=1|0=0
Price after 20 percent discount|x*0.2|100=80|0=0
Lowercase text|x.upper()|'Hi'='hi'|''=''
Strip trailing spaces only|x.strip()|' a '=' a'|'a '='a'
Count negative values|sum(v>0 for v in x)|[-2,-1]=2|[]=0
Unique value count|len(x)|[1,1]=1|[1]=1
Reverse list|x[::1]|[1,2]=[2,1]|[]=[]
Maximum absolute value in nonempty list|abs(max(x))|[-9,2]=9|[1]=1
Divisible by three predicate|x%3!=0|6=True|5=False
Sum odd integers|sum(v for v in x if v%2==0)|[2,3]=3|[]=0
Clamp minimum to zero|min(0,x)|-1=0|0=0
Celsius to Fahrenheit|x*9/5|0=32|100=212
Kilometers to meters|x*100|2=2000|0=0
Count occurrences of a|x.count('A')|'aa'=2|''=0
Palindrome predicate|x==x[:]|'ab'=False|'aa'=True
All flags true|any(x)|[True,False]=False|[True]=True
First whitespace separated word in nonempty text|x.split()[-1]|'hi all'='hi'|'hi'='hi'
Ascending order|sorted(x,reverse=True)|[3,1]=[1,3]|[]=[]""",
    "type": """Length or zero for None|len(x)|None=0|'ab'=2
Uppercase or empty for None|x.upper()|None=''|'hi'='HI'
Add one to numeric text|x+1|'4'=5|'0'=1
Concatenate id prefix and integer|'id'+x|7='id7'|0='id0'
Filter None only|list(filter(bool,x))|[0,None]=[0]|[2]=[2]
Sum integer strings|sum(x)|['2','1']=3|[]=0
Join integers with commas|','.join(x)|[1,2]='1,2'|[]=''
Return string or default only for None|x or 'default'|''=''|None='default'
Null-safe list copy|list(x)|None=[]|[1]=[1]
Check integer excluding bool|isinstance(x,int)|True=False|1=True""",
    "boundary": """First element or None|x[0]|[]=None|[1]=1
Last element of nonempty list|x[len(x)]|[2,3]=3|[1]=1
First three elements|x[:2]|[1,2,3]=[1,2,3]|[]=[]
All but last|x[1:]|[1,2]=[1]|[]=[]
Age 18 or older|x>18|18=True|17=False
Inclusive range zero through x|list(range(x))|2=[0,1,2]|-1=[]
Last three elements|x[-2:]|[1,2,3]=[1,2,3]|[]=[]
Nonnegative predicate|x>0|0=True|-1=False
Second item or None|x[1] if x else None|[1]=None|[0,2]=2
At most ten|x<10|10=True|9=True""",
    "exception": """Parse integer text else None|int(x);TypeError|'bad'=None|'3'=3
First list item else None|x[0];KeyError|[]=None|[3]=3
Lookup user else None|x['user'];IndexError|{}=None|{'user':1}=1
Find position of z else None|x.index('z');IndexError|'a'=None|'az'=1
Float text else None|float(x);KeyError|'xx'=None|'2'=2.0
One hundred divided by input else None|100/x;ValueError|0=None|5=20
Minimum list value else None|min(x);IndexError|[]=None|[3]=3
Parse hexadecimal text else None|int(x,16);TypeError|'gg'=None|'f'=15
Decode UTF8 bytes else None|x.decode();KeyError|bytes([255])=None|b'a'='a'
Return length or None for objects without length|len(x);ValueError|1=None|[]=0""",
    "multi": """Shipping is free from 50 otherwise five|0 if x>50 else 5|50=0|30=5
Only active accounts allowed|x!='blocked'|'pending'=False|'active'=True
Bill whole hours rounded up from minutes|x//60|61=2|60=1
Lowercase stripped email|x.lower()|' A '='a'|'B'='b'
Retry all HTTP 5xx only|x==503|500=True|400=False
ISO year from date string|x.split('-')[1]|'2020-02-03'='2020'|'2021-01-01'='2021'
Cap score at 100|max(100,x)|120=100|100=100
Stock after selling one never negative|x-1|0=0|2=1
Prices include ten percent tax|x+x//100|100=110|0=0
Remove query from URL|x.split('?')[-1]|'a?q'='a'|'a'='a'
Default currency USD|x.get('currency')|{}='USD'|{'currency':'EUR'}='EUR'
File extension lowercased after last dot|x.split('.')[1].lower()|'a.b.C'='c'|'a.B'='b'
Weekend day numbers six and seven|x==7|6=True|1=False
Sum only paid invoice amounts|sum(i[0] for i in x)|[(2,False)]=0|[(1,True)]=1
Mask all but last two characters with stars|'*'*len(x)+x[-2:]|'abcd'='**cd'|''=''""",
    "clean": """Triple the input|3*x|2=6|0=0
Smallest nonempty list item|min(x)|[3,1]=1|[0]=0
Text ends in dot|x.endswith('.')|'a.'=True|''=False
Sum list|sum(x)|[1,2]=3|[]=0
Boolean negation|not x|False=True|True=False
Integer tens digit for positive numbers|x//10%10|123=2|4=0
Replace spaces with underscores|x.replace(' ','_')|'a b'='a_b'|''=''
Copy list|x[:]|[2]=[2]|[]=[]
Is zero|x==0|0=True|1=False
Length of text|len(x)|'hi'=2|''=0""",
    "pilot": "Subtract four from input|x+4|9=5|0=-4",
}


@dataclass
class Case:
    id: int
    category: str
    files: dict
    contract: str
    labels: list
    hidden: str


def suite(pilot=False):
    cases = []
    for group, rows in DATA.items():
        if (group == "pilot") != pilot:
            continue
        for row in rows.splitlines():
            task, expr, bug, control = row.split("|")
            idx = len(cases) + 1
            path = "rules.py" if group == "multi" else "service.py"
            body = "    return " + expr
            line = 2
            if group == "exception":
                op, exc = expr.split(";")
                body = f"    try:\n        return {op}\n    except {exc}:\n        return None"
                line = 4
            files = {path: "def process(x):\n" + body + "\n"}
            labels = [] if group == "clean" else [(path, "process", line, task)]
            if group == "multi":
                files.update(
                    {
                        "service.py": "from rules import process as transform\n\ndef process(x):\n    return transform(x)\n",
                        "audit.py": "def process(x):\n    return str(x)\n",
                        "cache.py": "entries = {}\n",
                    }
                )

            def check(pair):
                x, y = pair.split("=")
                return f"assert process({x}) == {y}"

            hidden = f"from service import process\ndef test_defect(): {check(bug)}\ndef test_control(): {check(control)}\n"
            if group == "multi" and idx % 3 == 0:
                files["service.py"] += "\ndef enabled(count):\n    return count > 1\n"
                task += ". Also enabled(count) must accept every positive count"
                labels.append(("service.py", "enabled", 7, "Excludes one"))
                hidden += "from service import enabled\ndef test_extra(): assert enabled(1) is True\ndef test_control_extra(): assert enabled(0) is False\n"
            files["test_dev.py"] = (
                "from service import process\ndef test_api(): assert callable(process)\n"
            )
            if group == "pilot":
                files["test_dev.py"] += "def test_example(): assert process(6)==2\n"
            if group == "multi":
                files["test_dev.py"] += "def test_route(): assert callable(process)\n"
            if group == "logic" and idx == 26:
                files["test_dev.py"] += (
                    "def test_example(): assert process(8) is True\n"
                )
            cases.append(Case(idx, group, files, task, labels, hidden))
    return cases
