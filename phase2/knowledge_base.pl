% =====================================================================
%  KNOWLEDGE BASE - Python syntax errors and how to correct them
%  Phase 2: offline AI agent (no external APIs)
%
%  Format: Horn clauses (first-order definite clauses), Prolog-like.
%    head :- body1, body2.      means   body1 ∧ body2 ⇒ head
%  Variables start with an UPPER-case letter, constants with lower-case.
%
%  Observation facts about a source file (line(l3), starts_with(l3, def),
%  lacks_colon(l3), ...) are produced at run time by
%  agent/fact_extractor.py and added to this KB before inference.
% =====================================================================

% ---------------------------------------------------------------------
% Part A. Static facts: the Python language
% ---------------------------------------------------------------------
block_keyword(def).      block_keyword(class).   block_keyword(if).
block_keyword(elif).     block_keyword(else).    block_keyword(for).
block_keyword(while).    block_keyword(try).     block_keyword(except).
block_keyword(finally).  block_keyword(with).

conditional_keyword(if). conditional_keyword(elif). conditional_keyword(while).

% opening bracket kind -> the character that closes it
closer(paren, ')').      closer(bracket, ']').   closer(brace, '}').

% string delimiter kind -> the character that terminates it
quote_char(double, '"'). quote_char(single, "'").

% common misspellings of keywords / builtins  ->  correct word
misspelling(dfe, def).      misspelling(deff, def).    misspelling(fucntion, def).
misspelling(retrun, return). misspelling(reutrn, return). misspelling(retun, return).
misspelling(whlie, while).  misspelling(wile, while).
misspelling(improt, import). misspelling(imoprt, import).
misspelling(esle, else).    misspelling(elsif, elif).  misspelling(elseif, elif).
misspelling(fro, for).      misspelling(calss, class). misspelling(clas, class).
misspelling(pritn, print).  misspelling(lamda, lambda). misspelling(form, from).
misspelling(excpet, except). misspelling(expect, except). misspelling(tyr, try).

% ---------------------------------------------------------------------
% Part B. Rules: recognising the shape of a line
% ---------------------------------------------------------------------
compound_header(L)    :- starts_with(L, K), block_keyword(K).
conditional_header(L) :- starts_with(L, K), conditional_keyword(K).

% ---------------------------------------------------------------------
% Part C. Rules: detecting syntax errors
% ---------------------------------------------------------------------
% C1  a compound statement header must end with ':'
missing_colon(L) :- compound_header(L), lacks_colon(L).

% C2  an opening bracket that is never closed
unclosed_bracket(L, B) :- unmatched_open(L, B).

% C3  a closing bracket of the wrong kind
wrong_closer(L, Found, Expected) :- mismatched_close(L, Found, B), closer(B, Expected).

% C4  a string literal that is not terminated on its line
unclosed_string(L, Q) :- unterminated_string(L, K), quote_char(K, Q).

% C5  '=' (assignment) used where a comparison '==' is required
assign_in_condition(L) :- conditional_header(L), single_equals(L).

% C6  Python 2 print statement:  print "x"  (a name directly followed by an operand)
old_print(L) :- starts_with(L, print), followed_by_operand(L).

% C7  misspelt keyword at the start of a line (e.g.  retrun x,  whlie x < 3:)
misspelt_keyword(L, W, K) :- starts_with(L, W), misspelling(W, K), followed_by_operand(L).

% C8  a block header (with nothing after its ':') whose body is not indented
missing_indent(M) :- compound_header(L), empty_body(L), next_code_line(L, M),
                     not_indented_after(L, M).

% C9  an indented line that follows a plain (non-header) statement
unexpected_indent(M) :- next_code_line(L, M), indented_more(M, L), plain_statement(L).

% C10 a closing bracket that has no matching opening bracket
extra_closer(L, C) :- unexpected_close(L, C).

% ---------------------------------------------------------------------
% Part D. Rules: classifying the error (answers "what is wrong?")
% ---------------------------------------------------------------------
syntax_error(L, missing_colon)              :- missing_colon(L).
syntax_error(L, unclosed_bracket(B))        :- unclosed_bracket(L, B).
syntax_error(L, mismatched_bracket(F, E))   :- wrong_closer(L, F, E).
syntax_error(L, unterminated_string)        :- unclosed_string(L, Q).
syntax_error(L, assignment_in_condition)    :- assign_in_condition(L).
syntax_error(L, python2_print)              :- old_print(L).
syntax_error(L, misspelt_keyword(W, K))     :- misspelt_keyword(L, W, K).
syntax_error(L, missing_indentation)        :- missing_indent(L).
syntax_error(L, unexpected_indentation)     :- unexpected_indent(L).
syntax_error(L, extra_bracket(C))           :- extra_closer(L, C).

% ---------------------------------------------------------------------
% Part E. Rules: choosing the correction (answers "how do I fix it?")
% ---------------------------------------------------------------------
fix(L, append(':'))           :- missing_colon(L).
fix(L, append(C))             :- unclosed_bracket(L, B), closer(B, C).
fix(L, replace(F, E))         :- wrong_closer(L, F, E).
fix(L, append(Q))             :- unclosed_string(L, Q).
fix(L, replace('=', '=='))    :- assign_in_condition(L).
fix(L, wrap_in_parentheses)   :- old_print(L).
fix(L, replace(W, K))         :- misspelt_keyword(L, W, K).
fix(L, indent)                :- missing_indent(L).
fix(L, dedent)                :- unexpected_indent(L).
fix(L, delete(C))             :- extra_closer(L, C).

% ---------------------------------------------------------------------
% Part F. Rules: file level conclusions
% ---------------------------------------------------------------------
has_error(F)   :- in_file(L, F), syntax_error(L, E).
needs_repair(F) :- has_error(F).
