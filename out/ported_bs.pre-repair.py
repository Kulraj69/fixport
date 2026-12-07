"""Python 3 port of BeautifulSoup 3.2.2 (core path), by fixport.
Original: (c) Leonard Richardson, BSD license. See legacy_src/.
"""


class PageElement:
    def __init__(self, *a, **k):
        pass  # stub until this shell is ported


class NavigableString(str, PageElement):
    pass

    def __new__(cls, value):
        """Create a new NavigableString.

        When unpickling a NavigableString, this method is called with
        the string in DEFAULT_OUTPUT_ENCODING. That encoding needs to be
        passed in to the superclass's __new__ or the superclass won't know
        how to handle non-ASCII characters.
        """
        if isinstance(value, str):
            return str.__new__(cls, value)
        return str.__new__(cls, value, DEFAULT_OUTPUT_ENCODING)

    def __getnewargs__(self):
            return (NavigableString.__str__(self),)

    def __getattr__(self, attr):
            """text.string gives you text. This is for backwards
            compatibility for Navigable*String, but for CData* it lets you
            get the string without the CData wrapper."""
            if attr == 'string':
                return self
            else:
                raise AttributeError("'%s' object has no attribute '%s'" % (self.__class__.__name__, attr))

    def __unicode__(self):
            return str(self)




class CData(NavigableString):
    pass




class ProcessingInstruction(NavigableString):
    pass




class Comment(NavigableString):
    pass




class Declaration(NavigableString):
    pass




class Tag(PageElement):
    """Represents a found HTML tag with its attributes and contents."""

    def _convertEntities(self, match):
            """Used in a call to re.sub to replace HTML, XML, and numeric
            entities with the appropriate Unicode characters. If HTML
            entities are being converted, any unrecognized entities are
            escaped."""
            x = match.group(1)
            if self.convertHTMLEntities and x in name2codepoint:
                return chr(name2codepoint[x])
            elif x in self.XML_ENTITIES_TO_SPECIAL_CHARS:
                if self.convertXMLEntities:
                    return self.XML_ENTITIES_TO_SPECIAL_CHARS[x]
                else:
                    return '&%s;' % x
            elif len(x) > 0 and x[0] == '#':
                # Handle numeric entities
                if len(x) > 1 and x[1] == 'x':
                    return chr(int(x[2:], 16))
                else:
                    return chr(int(x[1:]))

            elif self.escapeUnrecognizedEntities:
                return '&amp;%s;' % x
            else:
                return '&%s;' % x

    def __init__(self, parser, name, attrs=None, parent=None,
                     previous=None):
            "Basic constructor."

            # We don't actually store the parser object: that lets extracted
            # chunks be garbage-collected
            self.parserClass = parser.__class__
            self.isSelfClosing = parser.isSelfClosingTag(name)
            self.name = name
            if attrs is None:
                attrs = []
            elif isinstance(attrs, dict):
                attrs = list(attrs.items())
            self.attrs = attrs
            self.contents = []
            self.setup(parent, previous)
            self.hidden = False
            self.containsSubstitutions = False
            self.convertHTMLEntities = parser.convertHTMLEntities
            self.convertXMLEntities = parser.convertXMLEntities
            self.escapeUnrecognizedEntities = parser.escapeUnrecognizedEntities

            # Convert any HTML, XML, or numeric entities in the attribute values.
            convert = lambda k, val: (k,
                                      re.sub(r"&(#\d+|#x[0-9a-fA-F]+|\w+);",
                                             self._convertEntities,
                                             val))
            self.attrs = list(map(convert, self.attrs))

    def getString(self):
            if (len(self.contents) == 1
                and isinstance(self.contents[0], NavigableString)):
                return self.contents[0]

    def setString(self, string):
            """Replace the contents of the tag with a string"""
            self.clear()
            self.append(string)

    def getText(self, separator=""):
            if not len(self.contents):
                return ""
            stopNode = self._lastRecursiveChild().next
            strings = []
            current = self.contents[0]
            while current is not stopNode:
                if isinstance(current, NavigableString):
                    strings.append(current.strip())
                current = current.next
            return separator.join(strings)

    def get(self, key, default=None):
            """Returns the value of the 'key' attribute for the tag, or
            the value given for 'default' if it doesn't have that
            attribute."""
            return self._getAttrMap().get(key, default)

    def clear(self):
            """Extract all children."""
            for child in self.contents[:]:
                child.extract()

    def index(self, element):
            for i, child in enumerate(self.contents):
                if child is element:
                    return i
            raise ValueError("Tag.index: element not in tag")

    def has_key(self, key):
            return key in self._getAttrMap()

    def __getitem__(self, key):
            """tag[key] returns the value of the 'key' attribute for the tag,
            and throws an exception if it's not there."""
            return self._getAttrMap()[key]

    def __iter__(self):
            "Iterating over a tag iterates over its contents."
            return iter(self.contents)

    def __len__(self):
            "The length of a tag is the length of its list of contents."
            return len(self.contents)

    def __contains__(self, x):
            return x in self.contents

    def __bool__(self):
            "A tag is non-None even if it has no contents."
            return True

    def __setitem__(self, key, value):
            """Setting tag[key] sets the value of the 'key' attribute for the
            tag."""
            self._getAttrMap()
            self.attrMap[key] = value
            found = False
            for i in range(0, len(self.attrs)):
                if self.attrs[i][0] == key:
                    self.attrs[i] = (key, value)
                    found = True
            if not found:
                self.attrs.append((key, value))
            self._getAttrMap()[key] = value

    def __delitem__(self, key):
            "Deleting tag[key] deletes all 'key' attributes for the tag."
            for item in self.attrs:
                if item[0] == key:
                    self.attrs.remove(item)
                    #We don't break because bad HTML can define the same
                    #attribute multiple times.
                self._getAttrMap()
                if key in self.attrMap:
                    del self.attrMap[key]

    def __call__(self, *args, **kwargs):
            """Calling a tag like a function is the same as calling its
            findAll() method. Eg. tag('a') returns a list of all the A tags
            found within this tag."""
            return self.findAll(*args, **kwargs)

    def __getattr__(self, tag):
            #print("Getattr %s.%s" % (self.__class__, tag))
            if len(tag) > 3 and tag.rfind('Tag') == len(tag)-3:
                return self.find(tag[:-3])
            elif tag.find('__') != 0:
                return self.find(tag)
            raise AttributeError("'%s' object has no attribute '%s'" % (self.__class__, tag))

    def __eq__(self, other):
            """Returns true iff this tag has the same name, the same attributes,
            and the same contents (recursively) as the given tag.

            NOTE: right now this will return false if two tags have the
            same attributes in a different order. Should this be fixed?"""
            if other is self:
                return True
            if not hasattr(other, 'name') or not hasattr(other, 'attrs') or not hasattr(other, 'contents') or self.name != other.name or self.attrs != other.attrs or len(self) != len(other):
                return False
            for i in range(0, len(self.contents)):
                if self.contents[i] != other.contents[i]:
                    return False
            return True

    def __ne__(self, other):
            """Returns true iff this tag is not identical to the other tag,
            as defined in __eq__."""
            return not self == other







    def decompose(self):
        """Recursively destroys the contents of this tree."""
        self.extract()
        if len(self.contents) == 0:
            return
        current = self.contents[0]
        while current is not None:
            next = current.next
            if isinstance(current, Tag):
                del current.contents[:]
            current.parent = None
            current.previous = None
            current.previousSibling = None
            current.next = None
            current.nextSibling = None
            current = next





    def find(self, name=None, attrs={}, recursive=True, text=None,
                 **kwargs):
            """Return only the first child of this Tag matching the given
            criteria."""
            r = None
            l = self.findAll(name, attrs, recursive, text, 1, **kwargs)
            if l:
                r = l[0]
            return r

    def findAll(self, name=None, attrs={}, recursive=True, text=None,
                    limit=None, **kwargs):
            """Extracts a list of Tag objects that match the given
            criteria.  You can specify the name of the Tag and any
            attributes you want the Tag to have.

            The value of a key-value pair in the 'attrs' map can be a
            string, a list of strings, a regular expression object, or a
            callable that takes a string and returns whether or not the
            string matches for some custom definition of 'matches'. The
            same is true of the tag name."""
            generator = self.recursiveChildGenerator
            if not recursive:
                generator = self.childGenerator
            return self._findAll(name, attrs, text, limit, generator, **kwargs)

    def fetchText(self, text=None, recursive=True, limit=None):
            return self.findAll(text=text, recursive=recursive, limit=limit)

    def firstText(self, text=None, recursive=True):
            return self.find(text=text, recursive=recursive)

    def _getAttrMap(self):
            """Initializes a map representation of this tag's attributes,
            if not already initialized."""
            if not getattr(self, 'attrMap'):
                self.attrMap = {}
                for (key, value) in self.attrs:
                    self.attrMap[key] = value
            return self.attrMap

    def childGenerator(self):
            # Just use the iterator from the contents
            return iter(self.contents)

    def recursiveChildGenerator(self):
            if not len(self.contents):
                return
            stopNode = self._lastRecursiveChild().next
            current = self.contents[0]
            while current is not stopNode:
                yield current
                current = current.next


class ResultSet(list):
    """A ResultSet is just a list that keeps track of the SoupStrainer
    that created it."""

    def __init__(self, source):
            list.__init__([])
            self.source = source


class SoupStrainer:
    """Encapsulates a number of ways of matching a markup element (tag or
    text)."""

    def __init__(self, name=None, attrs={}, text=None, **kwargs):
        self.name = name
        if isinstance(attrs, str):
            kwargs['class'] = _match_css_class(attrs)
            attrs = None
        if kwargs:
            if attrs:
                attrs = attrs.copy()
                attrs.update(kwargs)
            else:
                attrs = kwargs
        self.attrs = attrs
        self.text = text

    def __str__(self):
            if self.text:
                return str(self.text)
            else:
                return "%s|%s" % (self.name, self.attrs)

    def searchTag(self, markupName=None, markupAttrs={}):
            found = None
            markup = None
            if isinstance(markupName, Tag):
                markup = markupName
                markupAttrs = markup
            callFunctionWithTagData = callable(self.name) \
                                    and not isinstance(markupName, Tag)

            if (not self.name) \
                   or callFunctionWithTagData \
                   or (markup and self._matches(markup, self.name)) \
                   or (not markup and self._matches(markupName, self.name)):
                if callFunctionWithTagData:
                    match = self.name(markupName, markupAttrs)
                else:
                    match = True
                    markupAttrMap = None
                    for attr, matchAgainst in self.attrs.items():
                        if not markupAttrMap:
                             if hasattr(markupAttrs, 'get'):
                                markupAttrMap = markupAttrs
                             else:
                                markupAttrMap = {}
                                for k,v in markupAttrs:
                                    markupAttrMap[k] = v
                        attrValue = markupAttrMap.get(attr)
                        if not self._matches(attrValue, matchAgainst):
                            match = False
                            break
                if match:
                    if markup:
                        found = markup
                    else:
                        found = markupName
            return found






import re
from html.parser import HTMLParser

class BeautifulStoneSoup(Tag, HTMLParser):

    """This class contains the basic parser and search code. It defines
    a parser that knows nothing about tag behavior except for the
    following:

      You can't close a tag without closing all the tags it encloses.
      That is, "<foo><bar></foo>" actually means
      "<foo><bar></bar></foo>".

    [Another possible explanation is "<foo><bar /></foo>", but since
    this class defines no SELF_CLOSING_TAGS, it will never use that
    explanation.]

    This class is useful for parsing XML or made-up markup languages,
    or when BeautifulSoup makes an assumption counter to what you were
    expecting."""

    SELF_CLOSING_TAGS = {}
    NESTABLE_TAGS = {}
    RESET_NESTING_TAGS = {}
    QUOTE_TAGS = {}
    PRESERVE_WHITESPACE_TAGS = []

    MARKUP_MASSAGE = [(re.compile('(<[^<>]*)/>'),
                       lambda x: x.group(1) + ' />'),
                      (re.compile(r'<!\s+([^<>]*)>'),
                       lambda x: '<!' + x.group(1) + '>')
                      ]

    ROOT_TAG_NAME = '[document]'

    HTML_ENTITIES = "html"
    XML_ENTITIES = "xml"
    XHTML_ENTITIES = "xhtml"



    def convert_charref(self, name):
            """This method fixes a bug in Python's SGMLParser."""
            try:
                n = int(name)
            except ValueError:
                return
            if not 0 <= n <= 127 : # ASCII ends at 127, not 255
                return
            return self.convert_codepoint(n)





    def isSelfClosingTag(self, name):
            """Returns true iff the given string is the name of a
            self-closing tag according to this parser."""
            return name in self.SELF_CLOSING_TAGS \
                   or name in self.instanceSelfClosingTags

    def reset(self):
        Tag.__init__(self, self, self.ROOT_TAG_NAME)
        self.hidden = 1
        HTMLParser.reset(self)
        self.currentData = []
        self.currentTag = None
        self.tagStack = []
        self.quoteStack = []
        self.pushTag(self)

    def popTag(self):
        tag = self.tagStack.pop()

        if self.tagStack:
            self.currentTag = self.tagStack[-1]
        return self.currentTag

    def pushTag(self, tag):
            #print("Push", tag.name)
            if self.currentTag:
                self.currentTag.contents.append(tag)
            self.tagStack.append(tag)
            self.currentTag = self.tagStack[-1]

    def endData(self, containerClass=NavigableString):
            if self.currentData:
                currentData = ''.join(self.currentData)
                if (currentData.translate(self.STRIP_ASCII_SPACES) == '' and
                    not set([tag.name for tag in self.tagStack]).intersection(
                        self.PRESERVE_WHITESPACE_TAGS)):
                    if '\n' in currentData:
                        currentData = '\n'
                    else:
                        currentData = ' '
                self.currentData = []
                if self.parseOnlyThese and len(self.tagStack) <= 1 and \
                       (not self.parseOnlyThese.text or \
                        not self.parseOnlyThese.search(currentData)):
                    return
                o = containerClass(currentData)
                o.setup(self.currentTag, self.previous)
                if self.previous:
                    self.previous.next = o
                self.previous = o
                self.currentTag.contents.append(o)

    def _popToTag(self, name, inclusivePop=True):
            """Pops the tag stack up to and including the most recent
            instance of the given tag. If inclusivePop is false, pops the tag
            stack up to but *not* including the most recent instqance of
            the given tag."""
            #print "Popping to %s" % name
            if name == self.ROOT_TAG_NAME:
                return

            numPops = 0
            mostRecentTag = None
            for i in range(len(self.tagStack)-1, 0, -1):
                if name == self.tagStack[i].name:
                    numPops = len(self.tagStack)-i
                    break
            if not inclusivePop:
                numPops = numPops - 1

            for i in range(0, numPops):
                mostRecentTag = self.popTag()
            return mostRecentTag

    def _smartPop(self, name):

            """We need to pop up to the previous tag of this type, unless
            one of this tag's nesting reset triggers comes between this
            tag and the previous tag of this type, OR unless this tag is a
            generic nesting trigger and another generic nesting trigger
            comes between this tag and the previous tag of this type.

            Examples:
             <p>Foo<b>Bar *<p>* should pop to 'p', not 'b'.
             <p>Foo<table>Bar *<p>* should pop to 'table', not 'p'.
             <p>Foo<table><tr>Bar *<p>* should pop to 'tr', not 'p'.

             <li><ul><li> *<li>* should pop to 'ul', not the first 'li'.
             <tr><table><tr> *<tr>* should pop to 'table', not the first 'tr'
             <td><tr><td> *<td>* should pop to 'tr', not the first 'td'
            """

            nestingResetTriggers = self.NESTABLE_TAGS.get(name)
            isNestable = nestingResetTriggers is not None
            isResetNesting = name in self.RESET_NESTING_TAGS
            popTo = None
            inclusive = True
            for i in range(len(self.tagStack)-1, 0, -1):
                p = self.tagStack[i]
                if (not p or p.name == name) and not isNestable:
                    #Non-nestable tags get popped to the top or to their
                    #last occurance.
                    popTo = name
                    break
                if (nestingResetTriggers is not None
                    and p.name in nestingResetTriggers) \
                    or (nestingResetTriggers is None and isResetNesting
                        and p.name in self.RESET_NESTING_TAGS):

                    #If we encounter one of the nesting reset triggers
                    #peculiar to this tag, or we encounter another tag
                    #that causes nesting to reset, pop up to but not
                    #including that tag.
                    popTo = p.name
                    inclusive = False
                    break
                p = p.parent
            if popTo:
                self._popToTag(popTo, inclusive)

    def unknown_starttag(self, name, attrs, selfClosing=0):
            if self.quoteStack:
                attrs = ''.join([' %s="%s"' % (x, y) for x, y in attrs])
                self.handle_data('<%s%s>' % (name, attrs))
                return
            self.endData()

            if not self.isSelfClosingTag(name) and not selfClosing:
                self._smartPop(name)

            if self.parseOnlyThese and len(self.tagStack) <= 1 \
                   and (self.parseOnlyThese.text or not self.parseOnlyThese.searchTag(name, attrs)):
                return

            tag = Tag(self, name, attrs, self.currentTag, self.previous)
            if self.previous:
                self.previous.next = tag
            self.previous = tag
            self.pushTag(tag)
            if selfClosing or self.isSelfClosingTag(name):
                self.popTag()
            if name in self.QUOTE_TAGS:
                self.quoteStack.append(name)
                self.literal = 1
            return tag

    def unknown_endtag(self, name):
            #print "End tag %s" % name
            if self.quoteStack and self.quoteStack[-1] != name:
                #This is not a real end tag.
                #print "</%s> is not real!" % name
                self.handle_data('</%s>' % name)
                return
            self.endData()
            self._popToTag(name)
            if self.quoteStack and self.quoteStack[-1] == name:
                self.quoteStack.pop()
                self.literal = (len(self.quoteStack) > 0)

    def handle_data(self, data):
            self.currentData.append(data)

    def _toStringSubclass(self, text, subclass):
            """Adds a certain piece of text to the tree as a NavigableString
            subclass."""
            self.endData()
            self.handle_data(text)
            self.endData(subclass)

    def handle_pi(self, text):
            """Handle a processing instruction as a ProcessingInstruction
            object, possibly one with a %SOUP-ENCODING% slot into which an
            encoding will be plugged later."""
            if text[:3] == "xml":
                text = "xml version='1.0' encoding='%SOUP-ENCODING%'"
            self._toStringSubclass(text, ProcessingInstruction)

    def handle_comment(self, text):
            "Handle comments as Comment objects."
            self._toStringSubclass(text, Comment)

    def handle_charref(self, ref):
            "Handle character references as data."
            if self.convertEntities:
                data = chr(int(ref))
            else:
                data = '&#%s;' % ref
            self.handle_data(data)

    def handle_entityref(self, ref):
            """Handle entity references as data, possibly converting known
            HTML and/or XML entity references to the corresponding Unicode
            characters."""
            data = None
            if self.convertHTMLEntities:
                try:
                    data = chr(name2codepoint[ref])
                except KeyError:
                    pass

            if not data and self.convertXMLEntities:
                    data = self.XML_ENTITIES_TO_SPECIAL_CHARS.get(ref)

            if not data and self.convertHTMLEntities and \
                not self.XML_ENTITIES_TO_SPECIAL_CHARS.get(ref):
                    # TODO: We've got a problem here. We're told this is
                    # an entity reference, but it's not an XML entity
                    # reference or an HTML entity reference. Nonetheless,
                    # the logical thing to do is to pass it through as an
                    # unrecognized entity reference.
                    #
                    # Except: when the input is "&carol;" this function
                    # will be called with input "carol". When the input is
                    # "AT&T", this function will be called with input
                    # "T". We have no way of knowing whether a semicolon
                    # was present originally, so we don't know whether
                    # this is an unknown entity or just a misplaced
                    # ampersand.
                    #
                    # The more common case is a misplaced ampersand, so I
                    # escape the ampersand and omit the trailing semicolon.
                    data = "&amp;%s" % ref
            if not data:
                # This case is different from the one above, because we
                # haven't already gone through a supposedly comprehensive
                # mapping of entities to Unicode characters. We might not
                # have gone through any mapping at all. So the chances are
                # very high that this is a real entity, and not a
                # misplaced ampersand.
                data = "&%s;" % ref
            self.handle_data(data)

    def handle_decl(self, data):
            "Handle DOCTYPEs and the like as Declaration objects."
            self._toStringSubclass(data, Declaration)




class BeautifulSoup:
    def __init__(self, *a, **k):
        pass  # stub until this shell is ported


class UnicodeDammit:
    """A class for detecting the encoding of a *ML document and
    converting it to a Unicode string. If the source encoding is
    windows-1252, can replace MS smart quotes with their HTML or XML
    equivalents."""

    CHARSET_ALIASES = { "macintosh" : "mac-roman",
                        "x-sjis" : "shift-jis" }



    def _subMSChar(self, orig):
        """Changes a MS smart quote character to an XML or HTML
        entity."""
        sub = self.MS_CHARS.get(orig)
        if isinstance(sub, tuple):
            if self.smartQuotesTo == 'xml':
                sub = '&#x%s;' % sub[1]
            else:
                sub = '&%s;' % sub[0]
        return sub



    def _toUnicode(self, data, encoding):
        '''Given a string and its encoding, decodes the string into Unicode.
        %encoding is a string recognized by encodings.aliases'''

        # strip Byte Order Mark (if present)
        if (len(data) >= 4) and (data[:2] == b'\xfe\xff') \
               and (data[2:4] != b'\x00\x00'):
            encoding = 'utf-16be'
            data = data[2:]
        elif (len(data) >= 4) and (data[:2] == b'\xff\xfe') \
                 and (data[2:4] != b'\x00\x00'):
            encoding = 'utf-16le'
            data = data[2:]
        elif data[:3] == b'\xef\xbb\xbf':
            encoding = 'utf-8'
            data = data[3:]
        elif data[:4] == b'\x00\x00\xfe\xff':
            encoding = 'utf-32be'
            data = data[4:]
        elif data[:4] == b'\xff\xfe\x00\x00':
            encoding = 'utf-32le'
            data = data[4:]
        newdata = data.decode(encoding)
        return newdata



    def find_codec(self, charset):
            return self._codec(self.CHARSET_ALIASES.get(charset, charset)) \
                   or (charset and self._codec(charset.replace("-", ""))) \
                   or (charset and self._codec(charset.replace("-", "_"))) \
                   or charset

    def _codec(self, charset):
            if not charset: return charset
            codec = None
            try:
                codecs.lookup(charset)
                codec = charset
            except (LookupError, ValueError):
                pass
            return codec

    def _ebcdic_to_ascii(self, s):
            c = self.__class__
            if not c.EBCDIC_TO_ASCII_MAP:
                emap = (0,1,2,3,156,9,134,127,151,141,142,11,12,13,14,15,
                        16,17,18,19,157,133,8,135,24,25,146,143,28,29,30,31,
                        128,129,130,131,132,10,23,27,136,137,138,139,140,5,6,7,
                        144,145,22,147,148,149,150,4,152,153,154,155,20,21,158,26,
                        32,160,161,162,163,164,165,166,167,168,91,46,60,40,43,33,
                        38,169,170,171,172,173,174,175,176,177,93,36,42,41,59,94,
                        45,47,178,179,180,181,182,183,184,185,124,44,37,95,62,63,
                        186,187,188,189,190,191,192,193,194,96,58,35,64,39,61,34,
                        195,97,98,99,100,101,102,103,104,105,196,197,198,199,200,
                        201,202,106,107,108,109,110,111,112,113,114,203,204,205,
                        206,207,208,209,126,115,116,117,118,119,120,121,122,210,
                        211,212,213,214,215,216,217,218,219,220,221,222,223,224,
                        225,226,227,228,229,230,231,123,65,66,67,68,69,70,71,72,
                        73,232,233,234,235,236,237,125,74,75,76,77,78,79,80,81,
                        82,238,239,240,241,242,243,92,159,83,84,85,86,87,88,89,
                        90,244,245,246,247,248,249,48,49,50,51,52,53,54,55,56,57,
                        250,251,252,253,254,255)
                c.EBCDIC_TO_ASCII_MAP = bytes.maketrans(
                    bytes(range(256)), bytes(emap))
            return s.translate(c.EBCDIC_TO_ASCII_MAP)


def _match_css_class(str):
    """Build a RE to match the given CSS class."""
    return re.compile(r"(^|.*\s)%s($|\s)" % str)



